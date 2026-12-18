"""Experimental script for testing query parser"""


from rag.search_service.parsing import QueryParser


if __name__ == "__main__":
    query = "Как настроить VPN"
    parser = QueryParser()
    parsed_query = parser.parse_query(query)
    print(parsed_query.dict())
    
