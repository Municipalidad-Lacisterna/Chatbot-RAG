"""
Acceso a la base vectorial ChromaDB.

ChromaDB se usa como vector store local (privado, sin dependencias de red).
La colección almacena los fragmentos (chunks) de los documentos indexados,
cada uno con su embedding multilingüe para búsqueda semántica en español.
"""
import logging
from pathlib import PurePosixPath
import re

import chromadb
from chromadb.utils import embedding_functions
from app import settings
from app.text_normalizer import normalizar_basico

# Inicializar cliente persistente local
client = chromadb.PersistentClient(path=settings.PERSIST_DIRECTORY)

# Embedding multilingüe (optimizado para español)
_emb_fn = None

def _get_emb_fn():
    global _emb_fn
    if _emb_fn is None:
        try:
            _emb_fn = embedding_functions.SentenceTransformerEmbeddingFunction(
                model_name="paraphrase-multilingual-MiniLM-L12-v2"
            )
        except Exception as e:
            logging.error(f"[database] Error cargando modelo de embeddings desde HF: {e}")
            raise RuntimeError(f"Fallo crítico al cargar modelo de vectores: {e}") from e
    return _emb_fn


def get_collection(name: str = "municipal_docs"):
    """Obtiene (o crea) la colección de documentos."""
    return client.get_or_create_collection(name=name, embedding_function=_get_emb_fn())


_DECRETO = r"\bdecreto(?:\s+alcaldicio)?\s*(?:n(?:[.\s]*[º°o]|ro\.?|[úu]mero)\s*)?"
_FOLIO_DECRETO = re.compile(rf"{_DECRETO}([0-9]{{1,9}})\b", re.IGNORECASE)


def _fragmentos_por_folio(collection, question: str) -> tuple[list[str], list[str]]:
    folios = dict.fromkeys(
        match.group(1).lstrip("0") or "0" for match in _FOLIO_DECRETO.finditer(question)
    )
    fuentes = {}
    encabezados = []
    for folio in folios:
        numero = rf"0*{folio}\b"
        # Algunos PDF ubican el número en un encabezado antes del tipo de acto.
        cabecera = re.compile(
            rf"{_DECRETO}{numero}|(?m:^[# \t]*{numero}[ \t]*$)\s*#*\s*decreto\b",
            re.IGNORECASE,
        )
        candidatos = collection.get(
            where={"chunk_index": 0},
            where_document={"$contains": folio},
            include=["metadatas", "documents"],
        )
        for texto, metadata in zip(candidatos["documents"], candidatos["metadatas"]):
            if texto and metadata and metadata.get("source") and cabecera.search(texto):
                fuentes[metadata["source"]] = None
                encabezados.append(texto)
    return list(fuentes), encabezados


def _fuentes_mencionadas(collection, question: str) -> list[str]:
    pregunta = f" {normalizar_basico(question)} "
    metadatas = collection.get(include=["metadatas"])["metadatas"]
    fuentes = {m["source"] for m in metadatas if m and m.get("source")}
    coincidencias = {}
    for fuente in fuentes:
        nombre = PurePosixPath(fuente).stem
        titulo = normalizar_basico(nombre)
        sin_sufijo = re.sub(r" (?:\([0-9]+\)|\[[-\w]+\])$", "", nombre)
        alias = normalizar_basico(sin_sufijo).removeprefix("convenio ")
        for mencion in (titulo, alias):
            if len(mencion.split()) >= 2 and f" {mencion} " in pregunta:
                coincidencias[fuente] = mencion
                break
    # Si el usuario nombró el decreto y el nombre incluye el del manual,
    # conservar el título más específico.
    return sorted(
        fuente for fuente, titulo in coincidencias.items()
        if not any(f" {titulo} " in f" {otro} " for otro in coincidencias.values() if titulo != otro)
    )


def retrieve(question: str, k: int = None) -> list[str]:
    """
    Recupera los k fragmentos más relevantes para una pregunta.

    Retorna una lista de textos (strings), o lista vacía si no hay resultados.
    Es la función que el pipeline RAG usa como "retriever", envuelta luego
    como RunnableLambda para integrarse en la cadena LCEL.
    """
    k = k or settings.TOP_K
    try:
        collection = get_collection()
        fuentes, encabezados = _fragmentos_por_folio(collection, question)
        if not fuentes:
            fuentes = _fuentes_mencionadas(collection, question)
        filtros = {}
        if fuentes:
            origen = {"source": {"$in": fuentes}}
            filtros["where"] = origen
            if not encabezados:
                encabezados = collection.get(
                    where={"$and": [origen, {"chunk_index": 0}]},
                    include=["documents"],
                )["documents"] or []
        results = collection.query(query_texts=[question], n_results=k, **filtros)
    except Exception as e:
        logging.error(f"[database] Error en retrieve() al consultar ChromaDB: {e}")
        # Propagamos el error para que _chain.invoke() degrade a humano
        raise RuntimeError("Fallo en la base vectorial al recuperar contexto.") from e

    docs = (results.get("documents") or [[]])[0] or []
    textos = [d for d in encabezados + docs if isinstance(d, str) and d.strip()]
    return list(dict.fromkeys(textos))[:k] if encabezados else textos
