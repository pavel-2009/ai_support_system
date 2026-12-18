"""Experimental script for testing query parser"""

from rag.core.parsing import QueryParser


if __name__ == "__main__":
    query = (
        "Переезжаем в европейскую резидентность данных на Python SDK: почему при запросах в /v1/track "
        "с заголовком X-API-Key возвращается 410, а на приёмнике с взаимным TLS падает несовпадение подписи вебхука "
        "во время 12-часового окна ротации whsec_?"
    )
    parser = QueryParser()
    parsed_query = parser.parse(query)
    print(parsed_query.model_dump())
