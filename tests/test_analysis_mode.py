import json

from analysis_mode.batch_manager import build_batches
from analysis_mode.jsonl_loader import load_jsonl_bytes
from analysis_mode.manifest_manager import atomic_write_json, read_manifest
from analysis_mode.models import NormalizedChunk


def test_load_jsonl_accepts_aliases_and_sorts():
    rows = [
        {
            "id": "b",
            "doc_id": "doc1",
            "filename": "arquivo.pdf",
            "page": 2,
            "chunk_index": 2,
            "text": "segundo",
        },
        {
            "id": "a",
            "doc_id": "doc1",
            "filename": "arquivo.pdf",
            "page": 1,
            "chunk_index": 1,
            "text": "primeiro",
        },
    ]
    content = "\n".join(json.dumps(row) for row in rows).encode("utf-8")

    result = load_jsonl_bytes(content)

    assert [chunk.chunk_id for chunk in result.chunks] == ["a", "b"]
    assert result.chunks[0].pagina == 1
    assert result.chunks[0].texto == "primeiro"


def test_load_jsonl_keeps_processing_after_invalid_line():
    content = b'{"id": "ok", "text": "conteudo"}\n{invalid\n{"id": "empty", "text": ""}\n'

    result = load_jsonl_bytes(content)

    assert len(result.chunks) == 1
    assert result.invalid_count == 2
    assert {issue.code for issue in result.issues} >= {"invalid_json", "empty_text"}


def test_build_batches_preserves_order_and_respects_count():
    chunks = [
        NormalizedChunk(
            chunk_id=f"c{index}",
            document_id="doc",
            arquivo="doc.pdf",
            pagina=index,
            secao=None,
            ordem=index,
            texto="texto curto",
            linha_original=index,
        )
        for index in range(1, 5)
    ]

    batches = build_batches(chunks, max_tokens_per_batch=200, max_batches=10)

    flattened = [chunk.chunk_id for batch in batches for chunk in batch.chunks]
    assert flattened == ["c1", "c2", "c3", "c4"]
    assert all(batch.estimated_tokens <= 200 for batch in batches)


def test_large_chunk_is_split_without_losing_metadata():
    chunk = NormalizedChunk(
        chunk_id="c1",
        document_id="doc",
        arquivo="doc.pdf",
        pagina=1,
        secao="secao",
        ordem=1,
        texto="palavra " * 300,
        linha_original=1,
    )

    batches = build_batches([chunk], max_tokens_per_batch=80, max_batches=10)
    parts = [part for batch in batches for part in batch.chunks]

    assert len(parts) > 1
    assert all(part.chunk_id_original == "c1" for part in parts)
    assert all(part.arquivo == "doc.pdf" for part in parts)


def test_atomic_manifest_write(tmp_path):
    path = tmp_path / "manifest.json"

    atomic_write_json(path, {"status": "pending", "total_batches": 2})

    assert read_manifest(path)["status"] == "pending"
    assert not path.with_suffix(".json.tmp").exists()
