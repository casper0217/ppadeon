import sys, queue, shutil, time, csv
import numpy as np
from PIL import Image
from .classifier import analyze, color, kinds
from matting import trim_rails, edge58, adaptive581
from quality import tiny582, proof58
from garment_export import save_jpg, write_psd


class Session:
    def __init__(self, root, emit):
        self.root = root
        self.log = emit
        self.rows = []
        self.anchor = None
        self.number = 0
        self.jobs = queue.Queue()
        self.shapes = {}

    def add(self, p):
        try:
            f = analyze(p, self.shapes)
        except Exception:
            self.log("분석 불가 · 원본 확인 " + p.name)
            f = None
            role = "확인"
        else:
            role = "세부"
        if f is not None:
            if hasattr(self, "shots"):
                self.shots[p] = f
            k, c, front = f
            if self.anchor is not None:
                old, ref, _ = self.anchor
                dist = np.linalg.norm(c - ref)
                hasback = any(v == "후면" for _, v in self.rows)
                shape = float(
                    np.mean(abs(self.shapes[p] - self.shapes[self.rows[0][0]]))
                )
                if front and hasback and dist <= 8 and shape > 0.045:
                    if hasattr(self, "flags"):
                        self.flags[p] = "유사색 · 윤곽 차이 확인"
                    if shape > 0.115:
                        self.finish()
                elif k != old or dist > 38 or (front and hasback and dist > 8):
                    self.finish()
                elif dist > 22 and front:
                    if hasattr(self, "flags"):
                        self.flags[p] = "비슷한 제품 경계 확인"
                    self.log("비슷한 제품 · 분류 확인 " + p.name)
            elif self.rows:
                self.finish()
            if self.anchor is None:
                self.anchor = f
                role = "정면" if front or k == "bottom" else "후면"
            elif k == "bottom" or not front:
                role = "후면"
            else:
                role = "정면"
        self.rows.append((p, role))
        self.log(
            "제품 %03d  %s 추정  %s"
            % (self.number + len(getattr(self, "collect", [])) + 1, role, p.name)
        )

    def finish(self):
        if not self.rows:
            return
        if hasattr(self, "collect"):
            self.collect.append((self.anchor, self.rows))
            self.rows = []
            self.anchor = None
            return
        name = (
            "확인필요"
            if self.anchor is None
            else color(self.anchor[1]) + "_" + kinds[self.anchor[0]]
        )
        name = getattr(self, "manual_name", name)
        self.number += 1
        folder = self.root / ("%03d_" % self.number + name)
        folder.mkdir()
        copies = []
        for i, (p, role) in enumerate(self.rows, 1):
            dest = folder / "원본" / p.name
            dest.parent.mkdir(parents=True, exist_ok=True)
            try:
                with p.open("rb") as src, dest.open("xb") as out:
                    shutil.copyfileobj(src, out)
                if dest.stat().st_size != p.stat().st_size:
                    raise IOError("파일 변경")
                if role in ("정면", "후면"):
                    copies.append((dest, role, i))
            except OSError as e:
                self.log("복사 오류 · 촬영 폴더 확인 " + str(e))
        self.log(folder.name + " 분류 완료 · 누끼 대상 %d장" % len(copies))
        if hasattr(self, "report"):
            for p, role in self.rows:
                note = self.flags.get(p, "")
                if (
                    not self.anchor and not hasattr(self, "manual_name")
                ) or role == "확인":
                    note = "직접 확인"
                if not (folder / "원본" / p.name).exists():
                    note = "복사 오류"
                self.report.writerow(
                    [
                        folder.name,
                        ("'" if p.name.startswith(("=", "+", "-", "@")) else "")
                        + p.name,
                        role,
                        note,
                        "",
                        self.links.get(p, ""),
                    ]
                )
        if "--sort-only" in sys.argv:
            copies.clear()
        for dest, role, i in copies:
            self.jobs.put(
                (dest, folder / "누끼" / ("%02d_%s_%s_cut.png" % (i, role, dest.stem)))
            )
        self.rows = []
        self.anchor = None

    def render(self):
        import engine

        while True:
            job = self.jobs.get()
            if job is None:
                return
            src, dst = job
            try:
                self.log("누끼 작업 중 " + src.name)
                data = src.read_bytes()
                with Image.open(src) as a:
                    w, h = a.size
                    if a.getexif().get(274, 1) >= 5:
                        w, h = h, w
                im = engine.edit(
                    data, studio_mode=True, native_cut=True, pin_mode="off"
                )
                if im.size != (w, h):
                    raise ValueError("원본 크기 불일치")
                if (
                    im.getchannel("A").getextrema() != (0, 255)
                    or im.getpixel((0, 0))[3] > 0
                ):
                    raise ValueError("배경 분리 확인 필요")
                dst.parent.mkdir(exist_ok=True)
                tmp = dst.with_suffix(".part")
                if dst.parent.parent.name.endswith("상의"):
                    im = trim_rails(im)
                im_base = before = im
                try:
                    im, notes, count = edge58(before)
                    before = im
                    audit = {}
                    tick = time.perf_counter()
                    im, stats = adaptive581(im_base, before, audit)
                    audit["adaptive_ms"] = round(1000 * (time.perf_counter() - tick))
                    (
                        audit["high_changed"],
                        audit["medium_changed"],
                        audit["decrease"],
                        audit["increase"],
                    ) = stats
                    audit["dots58"], audit["holes58"] = tiny582(before)
                    audit["dots581"], audit["holes581"] = tiny582(im)
                    with dst.with_suffix(".audit.csv").open(
                        "w", encoding="utf-8-sig", newline=""
                    ) as report:
                        writer = csv.DictWriter(report, fieldnames=list(audit))
                        writer.writeheader()
                        writer.writerow(audit)
                    notes = ["5.8 기준 " + v for v in notes]
                    if (
                        audit["dots581"] > audit["dots58"]
                        or audit["holes581"] > audit["holes58"]
                    ):
                        notes.insert(0, "미세 점·구멍 증가 확인")
                    if audit["eligible"] < audit["band"] * 0.05:
                        notes.append("대비 보정 범위 작음 · 직접 확인")
                    self.log("대비 보정 고/중 · 투명도 증가/감소 " + str(stats))
                    proof58(before, im, dst, notes, sum(stats[:2]))
                    if notes:
                        self.log(src.name + " · " + " / ".join(notes))
                except Exception as err:
                    self.log("경계 검사 오류 · " + str(err))
                im.save(tmp, "PNG", dpi=(300, 300))
                psd = dst.with_suffix(".psd")
                part = psd.with_suffix(".psd.part")
                try:
                    write_psd(part, im)
                    tmp.rename(dst)
                    part.rename(psd)
                finally:
                    tmp.unlink(missing_ok=True)
                    part.unlink(missing_ok=True)
                self.log("누끼 저장 " + dst.name + " / " + psd.name)
                try:
                    self.log("흰 배경 JPG 저장 " + save_jpg(dst, im).name)
                except OSError as err:
                    self.log("JPG 저장 실패 · PNG 및 PSD 유지 " + str(err))
                if "--photoshop" in sys.argv:
                    try:
                        from ps_agent import prepare

                        self.log("Photoshop 레이어 저장 · " + prepare(src, psd).name)
                    except Exception as err:
                        self.log("기본 PNG 및 PSD 유지 · " + str(err)[:200])
            except Exception as e:
                self.log("보정 확인 필요 " + src.name + " " + str(e)[:130])
