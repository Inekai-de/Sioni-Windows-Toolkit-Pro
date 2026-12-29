"""Shared, bounded hardware inventory. Dynamic usage is never cached here."""
from contextvars import ContextVar
import ctypes as C
from ctypes import wintypes as W
import json
import os
import re
import threading
import time
from .process_capture import run_captured_process

_LOCK=threading.RLock()
_CACHE={}
_CANCEL=ContextVar("hardware_cancel",default=None)

def cached(key, loader, refresh=False):
    with _LOCK:
        stamp,value=_CACHE.get(key,(0,None))
        if not refresh and value and time.monotonic()-stamp<300:return value
        value=loader()
        _CACHE[key]=(time.monotonic(),value)
        return value

def invalidate():
    with _LOCK:_CACHE.clear()

class GUID(C.Structure):
    _fields_=[('a',C.c_uint32),('b',C.c_uint16),('c',C.c_uint16),('d',C.c_ubyte*8)]
class LUID(C.Structure):
    _fields_=[('low',C.c_uint32),('high',C.c_int32)]
class DESC(C.Structure):
    _fields_=[('name',C.c_wchar*128),('vendor',C.c_uint32),('device',C.c_uint32),('sub',C.c_uint32),('revision',C.c_uint32),('dedicated',C.c_size_t),('system',C.c_size_t),('shared',C.c_size_t),('luid',LUID),('flags',C.c_uint32)]

def _dxgi():
    if os.name!='nt':return []
    factory=C.c_void_p()
    def call(obj,index,result,*args):
        table=C.cast(obj,C.POINTER(C.POINTER(C.c_void_p))).contents
        return C.WINFUNCTYPE(result,C.c_void_p,*[a[0] for a in args])(table[index])(obj,*[a[1] for a in args])
    devices=[]
    try:
        dll=C.WinDLL('dxgi.dll')
        create=dll.CreateDXGIFactory1
        create.argtypes=[C.POINTER(GUID),C.POINTER(C.c_void_p)];create.restype=C.c_int32
        guid=GUID(0x770aae78,0xf26f,0x4dba,(C.c_ubyte*8)(0xa8,0x29,0x25,0x3c,0x83,0xd1,0xb3,0x87))
        if create(C.byref(guid),C.byref(factory))<0:return []
        for i in range(32):
            adapter=C.c_void_p()
            hr=call(factory,12,C.c_int32,(C.c_uint,i),(C.POINTER(C.c_void_p),C.byref(adapter)))
            if hr<0:break
            try:
                desc=DESC()
                if call(adapter,10,C.c_int32,(C.POINTER(DESC),C.byref(desc)))>=0 and not desc.flags&2:
                    devices.append(dict(name=desc.name,ram=int(desc.dedicated),shared=int(desc.shared),luid=f'{desc.luid.high & 0xffffffff:08x}:{desc.luid.low:08x}',vendor=desc.vendor,device=desc.device))
            finally:call(adapter,2,C.c_ulong)
    except (OSError,ValueError,AttributeError):return []
    finally:
        if factory.value:call(factory,2,C.c_ulong)
    return devices

_SCRIPT=r'''
$ErrorActionPreference='Stop'
$r=@{}
foreach($entry in @(@('cpu','Win32_Processor'),@('memory','Win32_PhysicalMemory'),@('arrays','Win32_PhysicalMemoryArray'),@('gpu','Win32_VideoController'),@('disks','MSFT_PhysicalDisk'))) {
 try {
  if($entry[0] -eq 'disks') { $r[$entry[0]]=@(Get-CimInstance -Namespace root/Microsoft/Windows/Storage -ClassName $entry[1] | Select-Object FriendlyName,Size,MediaType,BusType,HealthStatus,OperationalStatus) }
  else { $r[$entry[0]]=@(Get-CimInstance -ClassName $entry[1] | Select-Object Name,Capacity,ConfiguredClockSpeed,Speed,SMBIOSMemoryType,DeviceLocator,MemoryDevices,NumberOfCores,NumberOfLogicalProcessors,MaxClockSpeed,DriverVersion,PNPDeviceID) }
 } catch { $r[$entry[0]]=@() }
}
try { $r.visibleBytes=[Int64](Get-CimInstance Win32_OperatingSystem).TotalVisibleMemorySize*1024 } catch { $r.visibleBytes=$null }
$r | ConvertTo-Json -Depth 5 -Compress
'''
def _read_inventory():
    if os.name!='nt':return {}
    try:
        from .status_dashboard import _CANCEL_CHECK, _PROBE_DEADLINE
        check=_CANCEL.get() or _CANCEL_CHECK.get()
        if check is not None and check():return {}
        deadline=_PROBE_DEADLINE.get()
        budget=12 if deadline is None else max(1,min(12,int(deadline-time.monotonic())))
        result=run_captured_process(['powershell.exe','-NoLogo','-NoProfile','-NonInteractive','-Command',_SCRIPT],timeout=budget,cancel_requested=check)
        data=json.loads(result.stdout)
        return data if isinstance(data,dict) else {}
    except (OSError,ValueError,RuntimeError):return {}

def inventory():return cached('inventory',_read_inventory)
def gpus():
    def load():
        native=_dxgi()
        if native:return native
        return [dict(name=g.get('Name',''),ram=None,shared=None,luid=None) for g in inventory().get('gpu',[]) if g.get('Name') and not re.search('Microsoft Basic|Remote Display',g['Name'],re.I)]
    return cached('gpus',load)

def engine_loads(records):
    """Sum processes on each physical engine, then choose its busiest engine."""
    groups={}
    for row in records or []:
        match=re.search(r'luid_0x([0-9a-f]+)_0x([0-9a-f]+)_phys_(\d+)_eng_(\d+)',str(row.get('name','')),re.I)
        if not match:continue
        try:value=float(row['usage'])
        except (KeyError,TypeError,ValueError):continue
        if not 0<=value<=100:continue
        high,low,physical,engine=match.groups()
        key=(f'{int(high,16):08x}:{int(low,16):08x}',physical,engine)
        groups[key]=groups.get(key,0)+value
    result={}
    for (luid,physical,engine),value in groups.items():result[luid]=max(result.get(luid,0),min(value,100))
    return result

def _enrich_sample(sample,records):
    devices=gpus();loads=engine_loads(records)
    if not devices:
        sample.update(gpu_name='',gpu_vram_gb=None,gpu=None);return
    device=max(devices,key=lambda g:(loads.get(g.get('luid'),-1),g.get('ram') or 0))
    sample['gpu_name']=device['name'];sample['gpu_vram_gb']=device['ram']/1024**3 if device.get('ram') is not None else None
    sample['gpu']=loads.get(device.get('luid'))

def enrich_sample(sample,records,cancel_requested=None):
    token=_CANCEL.set(cancel_requested)
    try:
        if cancel_requested is None or not cancel_requested():_enrich_sample(sample,records)
    finally:_CANCEL.reset(token)

def localize_detail(text,translator):
    text=str(text or '')
    if translator is None:return text
    tr=translator.text if hasattr(translator,'text') else translator._tr
    patterns=[(r'Module: (\d+)', 'hardware248.modules','count'),
              (r'Konfigurierte Geschwindigkeit: ([^·;]+)','hardware248.speed','value'),
              (r'Für Windows nutzbar: ([^·;]+)','hardware248.usable','value'),
              (r'Physische Datenträger: (\d+)','hardware248.physical','count')]
    for pattern,key,field in patterns:
        text=re.sub(pattern,lambda m:tr(key,**{field:m.group(1).strip()}),text)
    return text
