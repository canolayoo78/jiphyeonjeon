from app.domain import ChunkRecord, MaterialJob, StagedMaterial, TaskType
from app.ingestion import PptxValidationLimits, chunk_presentation, parse_pptx
from app.ports import AssetStore, EmbeddingModel, IndexRepository


class ProcessMaterialJob:
    def __init__(
        self,
        asset_store: AssetStore,
        embedding_model: EmbeddingModel,
        repository: IndexRepository,
        *,
        model_name: str = "BAAI/bge-m3",
        model_revision: str,
        validation_limits: PptxValidationLimits = PptxValidationLimits(),
        chunk_max_chars: int = 1_200,
    ) -> None:
        self._asset_store = asset_store
        self._embedding_model = embedding_model
        self._repository = repository
        self._model_name = model_name
        self._model_revision = model_revision
        self._validation_limits = validation_limits
        self._chunk_max_chars = chunk_max_chars

    async def execute(self, job: MaterialJob) -> None:
        material = _staged_material(
            job, self._model_name, self._model_revision, self._chunk_max_chars
        )
        if job.taskType is TaskType.DELETE:
            await self._repository.delete_job(material)
            await self._asset_store.delete(job.inputRef.bucket, job.inputRef.objectKey)
            return

        source = await self._asset_store.read_pptx(job.inputRef.bucket, job.inputRef.objectKey)
        presentation = parse_pptx(source, limits=self._validation_limits)
        chunks = chunk_presentation(presentation, max_chars=self._chunk_max_chars)
        if not chunks:
            raise ValueError("PPTX contains no indexable text")
        embeddings = await self._embedding_model.embed([chunk.text for chunk in chunks])
        if len(embeddings) != len(chunks):
            raise ValueError("embedding result count does not match chunks")
        records = [
            ChunkRecord(
                chunk_index=chunk.chunk_index,
                page=chunk.page,
                text=chunk.text,
                content_hash=chunk.content_hash,
                embedding=embedding,
            )
            for chunk, embedding in zip(chunks, embeddings, strict=True)
        ]
        version_id = await self._repository.stage(material, records)
        await self._repository.activate(version_id)


def _staged_material(
    job: MaterialJob, model_name: str, model_revision: str, chunk_max_chars: int
) -> StagedMaterial:
    return StagedMaterial(
        job_id=job.jobId,
        idempotency_key=job.idempotencyKey,
        tenant_id=job.tenantId,
        course_id=job.courseId,
        lesson_id=job.lessonId,
        material_id=job.materialId,
        material_version=job.materialVersion,
        source_bucket=job.inputRef.bucket,
        source_object_key=job.inputRef.objectKey,
        correlation_id=job.correlationId,
        chunk_strategy=f"slide-max-{chunk_max_chars}-v1",
        model_name=model_name,
        model_revision=model_revision,
    )
