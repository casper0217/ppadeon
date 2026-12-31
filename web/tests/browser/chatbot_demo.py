"""Local chatbot rehearsal with deterministic answers and an isolated demo DB."""

import os
from pathlib import Path
import sys
import time
from tempfile import TemporaryDirectory

import uvicorn
from fastapi import HTTPException


FAIL_ONCE = {"가상 시간 초과 질문": 504, "가상 모델 장애 질문": 502}


def demo_answer(_instructions, _history, message):
    time.sleep(float(os.getenv("CHATBOT_TEST_MODEL_DELAY", "0")))
    if failure := FAIL_ONCE.pop(message, None):
        raise HTTPException(failure, "가상 모델 장애 응답")
    if "레퍼런스" in message:
        return "매트한 아이보리 배경과 부드러운 측광으로 세럼 패키지의 질감을 살려보세요."
    if "스튜디오" in message:
        return "뷰티 촬영을 등록한 스튜디오 후보를 확인하고, 견적 문의 화면에서 상세 조건을 입력하세요."
    return "촬영 관리에서 프로젝트 상태와 다음 단계를 확인할 수 있어요."


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    with TemporaryDirectory(prefix="ppadeon-chatbot-") as data_dir:
        os.environ.update(PPA_DEMO="1", PPA_DATA=data_dir)
        from backend import chatbot, core
        import server

        if os.getenv("CHATBOT_TEST_QA_STUDIOS") == "1":
            # 테스트 스튜디오만 공개된 운영 사이트와 같은 상태로 만든다.
            with core.transaction() as db:
                db.execute("UPDATE users SET is_qa=1 WHERE role='studio'")

        chatbot._ask_llm = demo_answer
        chatbot._pinterest_references = lambda _query: []
        uvicorn.run(server.app, host="127.0.0.1", port=int(sys.argv[1]))
