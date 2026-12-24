import csv, sys, time, threading, queue
from pathlib import Path
import numpy as np
from .session import Session
from .classifier import candidate_links, regroup, split_candidates, consecutive
from .review import corrected, files, review55
from .watcher import watch


def main():
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    source, out = map(lambda p: Path(p).resolve(), sys.argv[1:3])
    if source == out:
        raise ValueError("서로 다른 폴더를 선택하세요")
    root = out / time.strftime("옷결_%Y%m%d_%H%M%S")
    root.mkdir(parents=True)
    lock = threading.Lock()

    def log(s):
        with lock:
            print(s)
            with (root / "작업기록.txt").open("a", encoding="utf8") as stream:
                print(time.strftime("%H:%M:%S"), s, file=stream)

    seen = {} if "--existing" in sys.argv else files(source)
    sess = Session(root, log)
    commands = queue.Queue()

    def read():
        for line in sys.stdin:
            commands.put(line.strip())
        if "--batch" not in sys.argv and "--sort-only" not in sys.argv:
            commands.put("stop")

    threading.Thread(target=read, daemon=True).start()
    if "--sort-only" in sys.argv or "--batch" in sys.argv:
        snapshot = files(source)
        ordered = sorted(snapshot, key=lambda p: (snapshot[p][1], p.name))
        sess.flags = {}
        sess.shots = {}
        sess.links = {}
        count = 0
        with (root / "분류표.csv").open(
            "w", encoding="utf-8-sig", newline=""
        ) as report:
            sess.report = csv.writer(report)
            sess.report.writerow(
                [
                    "제품 폴더",
                    "원본 파일",
                    "유형 추정",
                    "검토 사항",
                    "수정 그룹",
                    "리버서블 예상 원제품 번호",
                ]
            )
            if not ordered and (source / "분류표.csv").exists():
                groups = corrected(source)
                if (source / "분류수정.csv").is_file():
                    log("분류수정.csv 적용")
                count = sum(map(len, groups))
                ordered = range(count)
                for rows in groups:
                    sess.manual_name = rows[0][0].parent.parent.name.split("_", 1)[1]
                    sess.rows = rows
                    sess.finish()
            else:
                sess.collect = []
                for p in ordered:
                    if not commands.empty() and commands.get() == "stop":
                        break
                    count += 1
                    log(f"분석 {count}/{len(ordered)} · {p.name}")
                    sess.add(p)
                sess.finish()
                log("확대 컷과 인접 제품의 특징점 비교 중")
                groups = split_candidates(sess.collect, sess.shots)
                groups = regroup(groups, sess.flags, log)
                sess.links = candidate_links(groups, sess.shots)
                for idx, (a, rs) in enumerate(groups[1:], 1):
                    prior, prev = groups[idx - 1]
                    first = rs[0][0]
                    if (
                        a
                        and prior
                        and a[0] == prior[0] == "top"
                        and rs[0][1] == "정면"
                        and all(r == "세부" for _, r in rs[1:])
                        and prev[-1][1] == "후면"
                        and any(r == "정면" for _, r in prev)
                        and consecutive(prev[-1][0], first)
                        and np.linalg.norm(a[1] - prior[1]) > 18
                        and first in sess.shapes
                        and prev[-1][0] in sess.shapes
                        and np.mean(abs(sess.shapes[first] - sess.shapes[prev[-1][0]]))
                        < 0.035
                    ):
                        sess.links[first] = f"{idx:03d}"
                for p, num in sess.links.items():
                    sess.flags[p] = "리버서블 후보 · 원제품 " + num + " 확인"
                    log(p.name + " · " + sess.flags[p])
                del sess.collect
                for sess.anchor, sess.rows in groups:
                    sess.finish()
        try:
            review55(root)
            log("분류검토.html 저장 완료")
        except Exception as e:
            log("검토 화면 생성 실패 · 분류표.csv 확인 " + str(e))
        if not sess.jobs.empty():
            log("분류 종료 · 예약된 누끼 저장 중")
            sess.jobs.put(None)
            sess.render()
        log(
            f"작업 종료 · {count}/{len(ordered)}장 · {sess.number}개 폴더 · 분류표 및 작업기록 확인"
        )
        return
    watch(sess, source, seen, commands, log)
