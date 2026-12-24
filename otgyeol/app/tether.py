"""Run the capture agent from a checkout or a standalone installation."""
from pathlib import Path
import sys
import cv2 as cv

if __name__ == "__main__":
    here = Path(__file__).resolve().parent
    agent = here.parent.parent / "agent"
    if not (here / "capture").is_dir():
        sys.path.insert(0, str(agent))
    cv.setNumThreads(3)
    from capture.main import main
    main()
