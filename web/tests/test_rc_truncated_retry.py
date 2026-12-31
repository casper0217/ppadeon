from test_deliveries import job, upload, archive, photo
from test_policy import env
from io import BytesIO
from zipfile import ZipFile
def test_truncated_retry_duplicate(job):
    core, client = job
    studio = client(1)
    raw = archive()
    def state():
        with core.transaction() as db:
            return db.execute("select doc from jobs where id=1").fetchone()["doc"]
    before=state()
    assert upload(studio,raw[:len(raw)//2]).status_code >= 400
    assert state()==before
    ok=upload(studio,raw)
    assert ok.status_code==200
    after=state()
    assert upload(studio,raw).status_code==409
    assert state()==after
    got=client(9).get("/api/jobs/1/deliveries/"+ok.json()["id"])
    z=ZipFile(BytesIO(got.content))
    assert len(z.namelist())==1 and z.read(z.namelist()[0])==photo()
