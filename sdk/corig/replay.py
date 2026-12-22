"""Replay CoRig CSV batches into any SampleStream consumer."""
from bisect import bisect_right
from collections.abc import Mapping
from contextlib import contextmanager
import csv
import errno
import io
from math import isfinite
from numbers import Real
import os
from pathlib import Path
from threading import Event, Lock, RLock, Thread
from time import monotonic, perf_counter_ns, sleep

from corig import action
from corig.streams import Samples, SampleStream


HISTORY_COLUMNS=("channel","time","value","unit")
_LOCK_TIMEOUT=5.0
_mutex_guard=Lock()
_mutexes={}
_win_kernel32=None


def _windows_kernel32():
    """Load the Win32 file APIs once for exclusive-share recording handles."""
    global _win_kernel32
    if _win_kernel32 is None:
        import ctypes
        from ctypes import wintypes
        library=ctypes.WinDLL("kernel32",use_last_error=True)
        library.CreateFileW.argtypes=[wintypes.LPCWSTR,wintypes.DWORD,wintypes.DWORD,ctypes.c_void_p,
                                      wintypes.DWORD,wintypes.DWORD,wintypes.HANDLE]
        library.CreateFileW.restype=wintypes.HANDLE
        library.CloseHandle.argtypes=[wintypes.HANDLE]
        library.CloseHandle.restype=wintypes.BOOL
        _win_kernel32=library
    return _win_kernel32


def _raise_open_error(error,path,create):
    """Translate Win32 sharing/file errors into actionable standard exceptions."""
    if error in (32,33):
        raise PermissionError(errno.EACCES,
                              "Recording is busy: another writer or deleter has it open; reload before retrying",
                              str(path)) from None
    if error in (80,183):
        raise FileExistsError(errno.EEXIST,"Recording already exists",str(path)) from None
    if error in (2,3):
        raise FileNotFoundError(errno.ENOENT,"Recording does not exist",str(path)) from None
    if error==5:
        raise PermissionError(errno.EACCES,"Recording cannot be opened for writing",str(path)) from None
    import ctypes
    raise OSError(error,ctypes.FormatError(error),str(path)) from None


def _open_recording(path,*,create=False):
    """Open a recording allowing readers only; Windows denies concurrent writers and deleters."""
    path=Path(path)
    if os.name=="nt":
        import ctypes
        import msvcrt
        from ctypes import wintypes
        kernel32=_windows_kernel32()
        handle=kernel32.CreateFileW(str(path),0x80000000|0x40000000,0x00000001,None,
                                    1 if create else 3,0x00000080,None)
        if handle==wintypes.HANDLE(-1).value:
            _raise_open_error(ctypes.get_last_error(),path,create)
        try:
            return msvcrt.open_osfhandle(handle,os.O_RDWR|os.O_APPEND|getattr(os,"O_BINARY",0)|getattr(os,"O_NOINHERIT",0))
        except BaseException:
            kernel32.CloseHandle(handle)
            raise
    flags=os.O_RDWR|os.O_APPEND|getattr(os,"O_BINARY",0)
    if create:flags|=os.O_CREAT|os.O_EXCL
    return os.open(path,flags,0o666 if create else 0o777)


def _history_mutex(path):
    """Serialize History writers in this process before taking the cross-process lock."""
    key=os.path.normcase(os.path.abspath(os.fspath(path)))
    with _mutex_guard:
        return _mutexes.setdefault(key,RLock())


@contextmanager
def _locked_recording(path,timeout=_LOCK_TIMEOUT):
    """Advisory per-folder lock beside recordings so separate TEMP environments cooperate."""
    target=Path(os.path.abspath(os.fspath(path)))
    handle=(target.parent/".corig-history.lock").open("a+b")
    if os.name=="nt":
        import msvcrt
        lock,unlock=msvcrt.LK_NBLCK,msvcrt.LK_UNLCK
        def hold():
            handle.seek(0)
            msvcrt.locking(handle.fileno(),lock,1)
        def release():
            handle.seek(0)
            msvcrt.locking(handle.fileno(),unlock,1)
    else:
        import fcntl
        def hold():
            fcntl.flock(handle.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        def release():
            fcntl.flock(handle.fileno(),fcntl.LOCK_UN)
    try:
        deadline=monotonic()+timeout
        while True:
            try:
                hold()
                break
            except OSError:
                if monotonic()>=deadline:
                    raise TimeoutError("Recording is busy") from None
                sleep(.02)
        try:
            yield
        finally:
            try:release()
            except OSError:pass
    finally:
        handle.close()


def _history_row(row,units,points,last,name,line):
    """Validate one History CSV row and merge it into full-precision points."""
    if len(row)!=4:raise ValueError(f"{name}:{line}: expected channel,time,value,unit")
    key,raw_time,raw_value,unit=row
    if not key:raise ValueError(f"{name}:{line}: missing channel")
    if units.setdefault(key,unit)!=unit:raise ValueError(f"{name}:{line}: changed unit for {key}")
    try:
        stamp=float(raw_time)
        value=float(raw_value) if raw_value else None
    except (TypeError,ValueError):
        raise ValueError(f"{name}:{line}: invalid sample") from None
    if not isfinite(stamp) or (value is not None and not isfinite(value)):
        raise ValueError(f"{name}:{line}: non-finite sample")
    values=points.setdefault(stamp,{})
    if key in values:raise ValueError(f"{name}:{line}: duplicate sample")
    values[key]=value
    if key not in last or stamp>last[key]:last[key]=stamp


def _valid_tail(row,units,points,last):
    """Decide whether an unterminated final line is a complete continuation."""
    if len(row)!=4:return False
    key,raw_time,raw_value,unit=row
    if not key:return False
    if key in units and units[key]!=unit:return False
    try:
        stamp=float(raw_time)
        value=float(raw_value) if raw_value else None
    except (TypeError,ValueError):
        return False
    if not isfinite(stamp) or (value is not None and not isfinite(value)):return False
    if key in last and stamp<=last[key]:return False
    return key not in points.get(stamp,{})


def _read_history(path,name):
    """Read complete History CSV rows, preserving a valid unterminated final row."""
    raw=Path(path).read_bytes()
    cut=raw.rfind(b"\n")
    complete=raw[:cut+1] if cut>=0 else b""
    tail=raw[cut+1:] if cut>=0 else raw
    try:
        text=complete.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ValueError(f"{name}: expected UTF-8 History CSV") from None
    reader=csv.reader(io.StringIO(text,newline=""))
    if next(reader,None)!=list(HISTORY_COLUMNS):
        raise ValueError(f"{name}: expected channel,time,value,unit header")
    units,points,last={},{},{}
    for line,row in enumerate(reader,2):
        _history_row(row,units,points,last,name,line)
    status,complete_size,prefix="none",len(complete),b""
    if tail:
        status="incomplete"
        row=None
        try:
            parsed=list(csv.reader(io.StringIO(tail.decode("utf-8"),newline="")))
            if len(parsed)==1:row=parsed[0]
        except (UnicodeDecodeError,csv.Error):
            row=None
        if row is not None and _valid_tail(row,units,points,last):
            status="valid"
            _history_row(row,units,points,last,name,"tail")
            prefix=b"\n" if tail.endswith(b"\r") else b"\r\n"
    return units,points,last,status,complete_size,prefix,tail if status=="incomplete" else b""


def _append_values(values):
    """Validate named channel values for one durable History sample."""
    if not isinstance(values,Mapping) or not values:
        raise ValueError("Expected named channel values")
    checked={}
    for key,value in values.items():
        if not isinstance(key,str) or not key:raise ValueError("Invalid channel name")
        if value is None:
            checked[key]=None
            continue
        if isinstance(value,bool) or not isinstance(value,Real):raise ValueError("Invalid sample value")
        number=float(value)
        if not isfinite(number):raise ValueError("Invalid sample value")
        checked[key]=number
    return checked


def _append_units(units):
    """Validate an optional channel-to-unit schema mapping."""
    if units is None:return None
    if not isinstance(units,Mapping):raise ValueError("Expected channel units")
    unit_map=dict(units)
    if any(not isinstance(k,str) or not isinstance(v,str) for k,v in unit_map.items()):
        raise ValueError("Expected text channel units")
    return unit_map


def _append_stamp(stamp):
    """Require a finite real timestamp for an appended sample."""
    if isinstance(stamp,bool) or not isinstance(stamp,Real):raise ValueError("Invalid timestamp")
    stamp=float(stamp)
    if not isfinite(stamp):raise ValueError("Invalid timestamp")
    return stamp


def _history_payload(checked,stamp,file_units,prefix=b"",header=False):
    """Encode complete History CSV rows, optionally preceded by a new-file header."""
    buffer=io.StringIO(newline="")
    writer=csv.writer(buffer)
    if header:writer.writerow(HISTORY_COLUMNS)
    for key,value in checked.items():
        writer.writerow((key,stamp,"" if value is None else value,file_units[key]))
    return prefix+buffer.getvalue().encode("utf8")


def _identity(st):
    return st.st_dev,st.st_ino


def _path_same(path,st):
    """Confirm the path still names the file described by this fstat result."""
    try:
        return _identity(os.stat(path))==_identity(st)
    except OSError:
        return False


def _read_at(fd,offset,length):
    """Read bytes at an offset without relying on the descriptor's append position."""
    chunks=[]
    remaining=length
    while remaining>0:
        try:
            if hasattr(os,"pread"):
                chunk=os.pread(fd,remaining,offset)
            else:
                os.lseek(fd,offset,os.SEEK_SET)
                chunk=os.read(fd,remaining)
        except OSError:
            return b""
        if not chunk:break
        chunks.append(chunk)
        offset+=len(chunk)
        remaining-=len(chunk)
    return b"".join(chunks)


def _rollback_appended(path,fd,payload,written,base_size,identity):
    """Remove only a contiguous tail confirmed to be this call's bytes; return (status, detail)."""
    if written<=0:return "ok",""
    try:
        info=os.fstat(fd)
        if _identity(info)!=identity:return "unsafe","file identity changed"
        size=info.st_size
        offset=size-written
        if offset<base_size:return "unsafe","file is shorter than the prior length"
        if _read_at(fd,offset,written)!=payload[:written]:return "unsafe","tail bytes are not ours"
        if offset!=base_size:
            # If our bytes still sit at the expected start, the tail belongs to a later writer.
            leading=_read_at(fd,base_size,min(written,size-base_size))
            if leading and leading==payload[:len(leading)]:return "unsafe","tail belongs to another writer"
        check=os.fstat(fd)
        if check.st_size!=size or _identity(check)!=identity or not _path_same(path,check):
            return "unsafe","file changed while verifying rollback"
        os.ftruncate(fd,offset)
        try:os.fsync(fd)
        except OSError as error:return "unsynced",str(error)
        return "ok",""
    except OSError as error:
        return "unsafe",str(error)


def _write_all(fd,payload):
    """Write every byte of a prepared payload or raise on a short write."""
    view=memoryview(payload)
    while view:
        written=os.write(fd,view)
        if written<=0:raise OSError("Short write")
        view=view[written:]


def _append_existing(path,payload,st,status,complete_size,tail):
    """Append rows under identity/state checks; roll back only bytes proven to be ours."""
    fd=_open_recording(path)
    written=0
    identity=_identity(st)
    base_size=st.st_size
    try:
        current=os.fstat(fd)
        if (_identity(current)!=identity or (current.st_size,current.st_mtime_ns)!=(st.st_size,st.st_mtime_ns)
                or not _path_same(path,current)):
            raise ValueError("Recording changed before append; reload before retrying")
        if status=="incomplete":
            if tail and _read_at(fd,current.st_size-len(tail),len(tail))!=tail:
                raise ValueError("Recording changed before append; reload before retrying")
            current=os.fstat(fd)
            if (_identity(current)!=identity or (current.st_size,current.st_mtime_ns)!=(st.st_size,st.st_mtime_ns)
                    or not _path_same(path,current)):
                raise ValueError("Recording changed before append; reload before retrying")
            os.ftruncate(fd,complete_size)
            base_size=complete_size
        current=os.fstat(fd)
        if (_identity(current)!=identity or current.st_size!=base_size
                or not _path_same(path,current)):
            raise ValueError("Recording changed before append; reload before retrying")
        try:
            view=memoryview(payload)
            while view:
                count=os.write(fd,view)
                if count<=0:raise OSError("Short write")
                written+=count
                view=view[count:]
            os.fsync(fd)
        except BaseException as error:
            status,detail=_rollback_appended(path,fd,payload,written,base_size,identity)
            if status=="ok" or written==0:raise
            if status=="unsynced":
                raise OSError(f"{error}; appended bytes were truncated but rollback fsync failed: {detail}; reload before retrying") from error
            raise OSError(f"{error}; recording changed concurrently and appended bytes could not be safely rolled back ({detail}); reload before retrying") from error
        after=os.fstat(fd)
        if _identity(after)!=identity or not _path_same(path,after):
            raise ValueError("Recording was replaced during append; reload before retrying")
        if after.st_size!=base_size+len(payload):
            status,detail=_rollback_appended(path,fd,payload,len(payload),base_size,identity)
            if status=="ok":
                raise ValueError("Recording changed during append; appended sample was rolled back; reload before retrying")
            if status=="unsynced":
                raise ValueError(f"Recording changed during append; appended sample was truncated but rollback fsync failed: {detail}; reload before retrying")
            raise ValueError(f"Recording changed during append; appended sample may remain because rollback was not safe ({detail}); reload before retrying")
        return after
    finally:
        os.close(fd)


def _create_recording(path,payload):
    """Exclusively create a recording, removing only this new file if writing fails."""
    fd=_open_recording(path,create=True)
    success=False
    created=None
    try:
        created=os.fstat(fd)
        _write_all(fd,payload)
        os.fsync(fd)
        updated=os.fstat(fd)
        success=True
        return updated
    finally:
        try:
            os.close(fd)
        finally:
            if not success and created is not None:
                try:
                    if _identity(os.stat(path))==_identity(created):path.unlink(missing_ok=True)
                except OSError:pass


class History:
    """Discover saved series across launches and play the selected rows on a shared clock."""
    def __init__(self,folder):
        self.folder=Path(folder)
        self.folder.mkdir(parents=True,exist_ok=True)
        self.rows=[]
        self.playing=False
        self.index=-1
        self.position=0
        self._lock=RLock()
        self._meta={}

    def recordings(self):
        """Index actual CSV files by name without mutating or reading unrelated files."""
        return sorted(p.name for p in self.folder.glob("*.csv") if p.is_file() and not p.is_symlink())

    def load(self,name,*,keys=None,start=None,end=None):
        """Reopen a Selection.export file and retain the same selection for plots and tables."""
        from corig.series import Series
        if name not in self.recordings():raise ValueError("Unknown recording")
        units,points,*_=_read_history(self.folder/name,name)
        if not units:raise ValueError(f"{name}: recording has no samples")
        series=Series(units,max(2,len(points)))
        for stamp,values in sorted(points.items()):series.append(stamp,**values)
        selection=series.selection(keys,start=start,end=end)
        self.select(selection)
        return selection

    def _recording_path(self,name):
        if (not isinstance(name,str) or not name or name in (".","..") or "/" in name or "\\" in name or ":" in name
                or "\0" in name or not name.endswith(".csv")):
            raise ValueError("Expected a .csv file name in the recordings folder")
        path=self.folder/name
        if path.is_symlink() or (path.exists() and not path.is_file()):
            raise ValueError("Recording must be a regular file")
        return path

    def _existing_state(self,path,name):
        """Return cached or freshly validated metadata for an existing recording."""
        st=path.stat()
        cached=self._meta.get(name)
        if cached and cached[:4]==(st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns):
            return st,dict(cached[4]),dict(cached[5]),"none",st.st_size,b"",b""
        file_units,_,last,status,complete_size,prefix,tail=_read_history(path,name)
        st2=path.stat()
        if (_identity(st2)!=_identity(st) or (st2.st_size,st2.st_mtime_ns)!=(st.st_size,st.st_mtime_ns)):
            raise ValueError("Recording changed while reading")
        return st2,file_units,last,status,complete_size,prefix,tail

    def append(self,name,stamp,values,*,units=None):
        """Append one sparse sample without replacing existing rows; failures keep old data."""
        path=self._recording_path(name)
        checked=_append_values(values)
        unit_map=_append_units(units)
        stamp=_append_stamp(stamp)
        with self._lock,_history_mutex(path),_locked_recording(path):
            path=self._recording_path(name)
            if path.exists():
                st,file_units,last,status,complete_size,prefix,tail=self._existing_state(path,name)
                if not file_units:
                    if unit_map is None or set(unit_map)!=set(checked):
                        raise ValueError("Supply matching channel units for an empty recording")
                    file_units=dict(unit_map)
                else:
                    if unit_map is not None and any(file_units.get(k)!=v for k,v in unit_map.items()):
                        raise ValueError("Changed unit")
                    if any(k not in file_units for k in checked):raise ValueError("Unknown channel")
                for key in checked:
                    if key in last and stamp<=last[key]:raise ValueError("Non-increasing timestamp")
                payload=_history_payload(checked,stamp,file_units,prefix if status=="valid" else b"")
                try:updated=_append_existing(path,payload,st,status,complete_size,tail)
                except BaseException:
                    self._meta.pop(name,None)
                    raise
                for key in checked:last[key]=stamp
            else:
                if unit_map is None or set(unit_map)!=set(checked):
                    raise ValueError("Supply matching channel units for a new recording")
                file_units=dict(unit_map)
                payload=_history_payload(checked,stamp,file_units,header=True)
                try:updated=_create_recording(path,payload)
                except BaseException:
                    self._meta.pop(name,None)
                    raise
                last={key:stamp for key in checked}
            self._meta[name]=(updated.st_dev,updated.st_ino,updated.st_size,updated.st_mtime_ns,
                              tuple(file_units.items()),tuple(last.items()))

    def select(self,selection):
        """Freeze playback at the selected range until explicitly reselected."""
        self.rows=selection.rows()
        self.playing=False
        self.seek(0 if self.rows else -1)

    def seek(self,index):
        if type(index) is not int:raise ValueError("Expected integer row index")
        if not (0<=index<len(self.rows) or (not self.rows and index==-1)):raise IndexError(index)
        self.index=index
        self.position=self.rows[index]["time"] if self.rows else 0

    def advance(self,ms):
        """Advance virtual or wall-clock playback without relying on paint frequency."""
        if not isfinite(ms) or ms<0:raise ValueError("Invalid duration")
        if not self.playing or not self.rows:return
        self.position+=ms/1000
        while self.index+1<len(self.rows) and self.rows[self.index+1]["time"]<=self.position:
            self.index+=1
        if self.index+1==len(self.rows):self.playing=False

    def state(self):
        return dict(index=self.index,playing=self.playing,count=len(self.rows),
                    current=self.rows[self.index] if self.rows else None)


class RecordingReplay:
    """Read a short recorder CSV into memory. Subscribe to values before play or step."""

    def __init__(self, path: str = ""):
        """Use the bundled example by default or pass a recorder CSV filename."""
        if not path and not hasattr(self,"sample"):
            raise ValueError("Supply the recording path")
        self.path = Path(path).resolve() if path else self.sample
        self._times: list[int] = []
        self._rows: list[tuple[float, ...]] = []
        with self.path.open(encoding="utf-8-sig", newline="") as file:
            reader = csv.reader(file)
            header = next(reader, [])
            channels = len(header) - 2
            if not 1 <= channels <= 6 or header != [
                    "frame", "received_ns", *[f"ch{i+1}" for i in range(channels)]]:
                raise ValueError("Expected frame,received_ns and one to six channels")
            for line, row in enumerate(reader, 2):
                if len(row) != len(header):
                    raise ValueError(f"Wrong column count at row {line}")
                timestamp = int(row[1])
                values = tuple(map(float, row[2:]))
                if (self._times and timestamp < self._times[-1]) or any(
                        not isfinite(v) or abs(v) > 3.40282347e38 for v in values):
                    raise ValueError(f"Invalid timestamp order or channel value at row {line}")
                self._times.append(timestamp)
                self._rows.append(values)
        if not self._rows:
            raise ValueError("Recording has no samples")
        self.values = SampleStream(channels)
        self.speed = 1.0
        self._cursor = 0
        self._lock = Lock()
        self._stop = Event()
        self._worker: Thread | None = None
        self._error = ""

    def _emit(self, end: int) -> None:
        # Keep the source position one-based but re-stamp batches for downstream latency metrics.
        with self._lock:
            self.values.publish(Samples(self._cursor + 1, perf_counter_ns(),
                                        tuple(self._rows[self._cursor:end])))
            self._cursor = end

    def _run(self) -> None:
        origin = perf_counter_ns()
        start = self._times[self._cursor]
        try:
            while self._cursor < len(self._rows):
                stamp = self._times[self._cursor]
                if self._stop.wait(max(0, origin + (stamp-start)/self.speed - perf_counter_ns()) / 1e9):
                    break
                self._emit(bisect_right(self._times, stamp, self._cursor))
        except Exception as exc:
            self._error = str(exc)

    @action
    def play(self) -> None:
        """Resume with recorded intervals. Start over at the end of the trace."""
        if self._worker and self._worker.is_alive():
            return
        if self._cursor == len(self._rows):
            self._cursor = 0
        self._error = ""
        self._stop.clear()
        self._worker = Thread(target=self._run)
        self._worker.start()

    @action
    def pause(self) -> None:
        """Wait for any active batch to finish and hold the cursor."""
        self._stop.set()
        if self._worker:
            self._worker.join()
            self._worker = None

    @action
    def step(self, count: int = 1) -> None:
        """Pause and advance by up to count rows without waiting."""
        if type(count) is not int or count < 1:
            raise ValueError("Step count must be positive")
        self.pause()
        if self._cursor < len(self._rows):
            self._emit(min(len(self._rows), self._cursor + count))

    @action
    def seek(self, cursor: int):
        """Pause at a row boundary and publish a bounded preview ending at the cursor."""
        if type(cursor) is not int or not 0 <= cursor <= len(self._rows):
            raise ValueError("Row outside the file")
        self.pause()
        self._cursor = max(0, cursor - 4096)
        if cursor:
            self._emit(cursor)

    @action
    def set_speed(self, speed: str):
        """Rebase the playback clock without skipping rows."""
        value = float(speed)
        if value not in (.25,.5,1,2,4,8):
            raise ValueError("Unsupported playback speed")
        resume = self.state()["playing"]
        self.pause()
        self.speed = value
        if resume and self._cursor < len(self._rows):
            self.play()

    def state(self) -> dict:
        """Report file position separately from total samples emitted across passes."""
        with self._lock:
            return dict(file=self.path.name, speed=self.speed, channels=self.values.channels, cursor=self._cursor,
                        total=len(self._rows), playing=bool(self._worker and self._worker.is_alive()),
                        error=self._error)

    def close(self) -> None:
        """Release the producer before disconnecting its subscribers."""
        self.pause()
