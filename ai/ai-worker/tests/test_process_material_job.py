from io import BytesIO
from uuid import UUID

from pptx import Presentation
from pptx.util import Inches

from app.application import ProcessMaterialJob
from app.domain import MaterialJob


def job(task_type="MATERIAL_INDEX") -> MaterialJob:
    return MaterialJob.model_validate(
        {
            "contractVersion": "1",
            "jobId": "job-1",
            "idempotencyKey": "material-1-v1",
            "taskType": task_type,
            "tenantId": "tenant-1",
            "courseId": "11111111-1111-4111-8111-111111111111",
            "lessonId": "22222222-2222-4222-8222-222222222222",
            "materialId": "33333333-3333-4333-8333-333333333333",
            "materialVersion": 1,
            "inputRef": {"bucket": "materials", "objectKey": "lesson/one.pptx"},
            "correlationId": "correlation-1",
        }
    )


def pptx_bytes() -> bytes:
    presentation = Presentation()
    slide = presentation.slides.add_slide(presentation.slide_layouts[6])
    slide.shapes.add_textbox(Inches(1), Inches(1), Inches(4), Inches(1)).text = "hello"
    buffer = BytesIO()
    presentation.save(buffer)
    return buffer.getvalue()


class Assets:
    def __init__(self, calls=None):
        self.deleted = []
        self.calls = calls

    async def read_pptx(self, bucket, key):
        if self.calls is not None:
            self.calls.append("asset.read")
        return pptx_bytes()

    async def delete(self, bucket, key):
        if self.calls is not None:
            self.calls.append("asset.delete")
        self.deleted.append((bucket, key))


class Embedder:
    def __init__(self, calls=None):
        self.calls = calls

    async def embed(self, texts):
        if self.calls is not None:
            self.calls.append("embed")
        self.texts = texts
        return [[1.0] * 1024 for _ in texts]


class Repository:
    def __init__(self, calls=None):
        self.staged = None
        self.activated = None
        self.deleted = None
        self.calls = calls

    async def stage(self, material, chunks):
        if self.calls is not None:
            self.calls.append("repository.stage")
        self.staged = (material, chunks)
        return 10

    async def activate(self, version_id):
        if self.calls is not None:
            self.calls.append("repository.activate")
        self.activated = version_id

    async def delete_job(self, material):
        if self.calls is not None:
            self.calls.append("repository.delete")
        self.deleted = material
        return 1


async def test_index_runs_parse_embed_stage_activate_in_order() -> None:
    calls = []
    assets, embedder, repository = Assets(calls), Embedder(calls), Repository(calls)

    await ProcessMaterialJob(
        assets, embedder, repository, model_revision="abcdef1"
    ).execute(job())

    assert embedder.texts == ["hello"]
    assert repository.staged[1][0].page == 1
    assert repository.activated == 10
    assert calls == ["asset.read", "embed", "repository.stage", "repository.activate"]


async def test_delete_checks_index_version_before_removing_object() -> None:
    calls = []
    assets, repository = Assets(calls), Repository(calls)

    await ProcessMaterialJob(
        assets, Embedder(), repository, model_revision="abcdef1"
    ).execute(job("MATERIAL_DELETE"))

    assert assets.deleted == [("materials", "lesson/one.pptx")]
    assert repository.deleted.material_id == UUID(
        "33333333-3333-4333-8333-333333333333"
    )
    assert repository.staged is None
    assert calls == ["repository.delete", "asset.delete"]
