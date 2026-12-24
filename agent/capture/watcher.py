import threading, time
from PIL import Image
from .review import files


def watch(sess, source, seen, commands, log):
    worker = threading.Thread(target=sess.render, daemon=True)
    worker.start()
    log("감시 시작 · " + str(sess.root))
    pending = {}
    action = ""
    while True:
        if not action and not commands.empty():
            action = commands.get()
        try:
            now = files(source)
        except OSError as e:
            log("폴더 접근 오류 " + str(e))
            if action == "stop":
                break
            time.sleep(2)
            continue
        for p in list(pending):
            if p not in now:
                del pending[p]
        for p, stamp in now.items():
            if seen.get(p) != stamp and pending.get(p, (None,))[0] != stamp:
                pending[p] = (stamp, time.monotonic())
        for p in sorted(pending, key=lambda p: (pending[p][0][1], p.name)):
            stamp, t = pending[p]
            if time.monotonic() - t < 2:
                break
            try:
                with Image.open(p) as a:
                    a.verify()
                with Image.open(p) as a:
                    a.load()
            except Exception:
                if time.monotonic() - t < 12:
                    break
                log("저장 미완료 · 원본 확인 " + p.name)
            else:
                sess.add(p)
            seen[p] = stamp
            del pending[p]
        if action and not pending:
            sess.finish()
            if action == "stop":
                break
            action = ""
            log("다음 제품 대기")
        time.sleep(0.55)
    sess.finish()
    sess.jobs.put(None)
    worker.join()
    log("촬영 종료 · 작업 기록을 확인하세요")
