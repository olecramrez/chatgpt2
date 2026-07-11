from __future__ import annotations

from .models import AnalysisBatch, NormalizedChunk
from .token_manager import count_tokens

PROMPT_VERSION = "1.0"


def format_chunk_markdown(chunk: NormalizedChunk) -> str:
    """Render a chunk with metadata in model-friendly Markdown."""
    pagina = chunk.pagina if chunk.pagina is not None else "nao informada"
    secao = chunk.secao or "nao informada"
    overlap = "\n**Sobreposicao:** sim" if chunk.is_overlap else ""
    original = (
        f"\n**Chunk original:** {chunk.chunk_id_original}"
        if chunk.chunk_id_original
        else ""
    )
    part = (
        f"\n**Parte:** {chunk.parte} de {chunk.total_partes}"
        if chunk.parte and chunk.total_partes
        else ""
    )

    return (
        "---\n\n"
        "## Chunk\n\n"
        f"**Chunk ID:** {chunk.chunk_id}\n"
        f"**Documento:** {chunk.arquivo}\n"
        f"**Documento ID:** {chunk.document_id}\n"
        f"**Pagina:** {pagina}\n"
        f"**Secao:** {secao}\n"
        f"**Ordem:** {chunk.ordem}"
        f"{overlap}{original}{part}\n\n"
        "### Conteudo\n\n"
        f"{chunk.texto}\n\n"
        "---"
    )


def format_batch_content(batch: AnalysisBatch) -> str:
    return "\n\n".join(format_chunk_markdown(chunk) for chunk in batch.chunks)


def build_batch_prompt(
    batch: AnalysisBatch,
    user_instruction: str,
    total_batches: int,
) -> str:
    batch_content = format_batch_content(batch)
    return f"""Voce esta analisando uma parte de um processo documental maior.

Esta e a parte {batch.batch_id} de {total_batches}.

Sua tarefa global e:

{user_instruction}

Regras obrigatorias:

1. Analise profundamente todo o conteudo deste lote.
2. Nao produza ainda a conclusao final do processo.
3. Nao presuma que este lote contem todo o documento.
4. Extraia todas as informacoes potencialmente relevantes para a tarefa global.
5. Preserve fatos, datas, valores, nomes, decisoes, argumentos e conclusoes.
6. Identifique inconsistencias internas.
7. Identifique riscos, lacunas, excecoes, ressalvas e contradicoes.
8. Diferencie claramente fato documental de interpretacao.
9. Nao invente informacoes.
10. Preserve as referencias ao arquivo, pagina e chunk.
11. Nao descarte informacoes apenas porque parecem repetidas.
12. Informe quando o conteudo estiver incompleto ou depender de outra parte do processo.
13. Nao conclua que algo nao existe no processo; informe apenas que nao foi localizado neste lote.
14. Retorne a analise em Markdown estruturado.
15. Nao use conhecimento externo como se estivesse presente nos documentos.

Estrutura obrigatoria da resposta:

# Analise do lote {batch.batch_id}

## Escopo do lote

## Sintese factual

## Eventos e cronologia

## Achados relevantes

Para cada achado:

### Achado N - Titulo

**Descricao:**

**Classificacao:** fato, risco, inconsistencia, lacuna, decisao, obrigacao, manifestacao, evidencia ou outro.

**Documento:**

**Pagina:**

**Chunk:**

**Trecho de apoio:**

**Interpretacao:**

**Relacao com a tarefa global:**

**Grau de confianca:** alto, medio ou baixo.

## Riscos identificados

## Inconsistencias e contradicoes

## Lacunas ou informacoes pendentes

## Decisoes e conclusoes registradas

## Obrigacoes, prazos e responsaveis

## Pessoas, orgaos e entidades relevantes

## Pontos que dependem de outros lotes

## Referencias utilizadas

Conteudo do lote:

{batch_content}
"""


def build_consolidation_prompt(
    partial_analyses: list[str],
    user_instruction: str,
) -> str:
    partial_analyses_text = "\n\n".join(partial_analyses)
    return f"""Voce recebeu analises parciais de diferentes partes de um unico processo documental.

A tarefa global solicitada pelo usuario e:

{user_instruction}

As analises parciais representam, em conjunto, a leitura integral do conteudo disponivel.

Sua tarefa e produzir uma analise final unica, coerente e fundamentada.

Regras obrigatorias:

1. Considere conjuntamente todas as analises parciais.
2. Nao trate os lotes como documentos independentes.
3. Relacione informacoes encontradas em lotes diferentes.
4. Agrupe achados equivalentes.
5. Elimine duplicidades causadas por sobreposicao de chunks.
6. Preserve divergencias e contradicoes reais.
7. Nao transforme ausencia em um lote em ausencia no processo completo.
8. Diferencie fatos documentais de inferencias.
9. Nao invente fatos, normas, paginas ou documentos.
10. Toda conclusao relevante deve apontar suas evidencias.
11. Preserve documento, pagina e chunk sempre que disponiveis.
12. Informe limitacoes documentais ou incertezas.
13. Identifique relacoes cronologicas.
14. Observe mudancas de entendimento ao longo do processo.
15. Destaque decisoes que nao estejam coerentes com manifestacoes anteriores.
16. Considere excecoes, ressalvas e condicionantes.
17. Produza resposta em Markdown.
18. Nao mencione limitacoes de janela de contexto nem o processamento em lotes, salvo quando isso for tecnicamente relevante para uma limitacao real.

Estrutura obrigatoria:

# Analise integral do processo

## Resumo executivo

## Escopo e documentos analisados

## Contexto e cronologia

## Principais fatos

## Principais achados

Para cada achado:

### Achado N - Titulo

**Descricao:**

**Fundamentacao documental:**

**Documentos e paginas:**

**Chunks relacionados:**

**Analise:**

**Impacto ou relevancia:**

**Grau de confianca:**

## Riscos identificados

## Inconsistencias e contradicoes

## Lacunas documentais

## Decisoes, manifestacoes e fundamentos

## Obrigacoes, prazos e responsaveis

## Relacoes entre diferentes partes do processo

## Conclusao

## Limitacoes da analise

## Referencias documentais

Analises parciais:

{partial_analyses_text}
"""


def estimate_batch_prompt_tokens(
    user_instruction: str,
    model: str | None = None,
) -> int:
    sample_prompt = build_batch_prompt(
        batch=AnalysisBatch(
            batch_id=1,
            chunks=[],
            estimated_tokens=0,
            first_chunk_id="",
            last_chunk_id="",
            documents=[],
        ),
        user_instruction=user_instruction,
        total_batches=1,
    )
    return count_tokens(sample_prompt, model=model)

