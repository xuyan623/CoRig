"""Pace six channels through a second com0com pair. Verify the entire CSV."""
import csv
import json
import time
from threading import Event, Thread
import serial
import scope as test

port, peer = test.pairs(2)[1]
path = test.out / "continuous.csv"
done = Event()
reports = []


def monitor():
    while not done.wait(15):
        state = test.cli("inspect")
        reports.append(dict(elapsed=time.perf_counter()-start, render=state["render"],
                            errors=state["display_errors"], record=state["resources"]["record"]))
        print(reports[-1], flush=True)


try:
    with serial.Serial(peer, 921600, write_timeout=3) as source:
        info = test.cli("run", test.entry, "--hidden")
        test.cli("call", "port.open", "port="+port, "baudrate=921600")
        test.cli("call", "record.start", "path="+str(path))
        start = time.perf_counter()
        watcher = Thread(target=monitor)
        watcher.start()
        try:
            for batch in range(60000):
                block = b"".join(test.row.pack(i,-i,i%97,i%17,i%11,i%3)
                                 for i in range(batch*100+1,batch*100+101))
                assert source.write(block) == len(block)
                time.sleep(max(0, start+(batch+1)*.01-time.perf_counter()))
            elapsed = time.perf_counter()-start
        finally:
            done.set()
            watcher.join()
        test.wait_for("decoder","frames",6000000)
        state = test.cli("call","record.stop")["resources"]
        test.cli("stop")
    assert state["record"]["written"]==6000000 and state["record"]["dropped"]==0
    with path.open(newline="") as file:
        reader=csv.reader(file)
        next(reader)
        for i,row in enumerate(reader,1):
            assert int(row[0])==i and tuple(map(float,row[2:]))==(i,-i,i%97,i%17,i%11,i%3),i
    assert i==6000000
    print("verified",i,elapsed,"seconds",flush=True)
    reports.append(dict(rows=i,elapsed=elapsed,record=state["record"]))
finally:
    if test.app:
        test.cli("stop")
    (test.out/"endurance.json").write_text(json.dumps(reports,indent=2),"utf8")
