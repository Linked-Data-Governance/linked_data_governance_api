from SPARQLWrapper import SPARQLWrapper2, JSON


class Sparql:

    @staticmethod
    def run_sparql_query(query: str, endpoint: str, named_graph: str):
        """
        Utility function to run a SPARQL query and return the results.
        """
        sparql = SPARQLWrapper2(endpoint)
        sparql.addParameter("default-graph-uri", named_graph)
        sparql.setQuery(query)
        sparql.setReturnFormat(JSON)
        try:
            return sparql.query().bindings
        except Exception as e:
            print(f"An error occurred: {e}")
            return None

    @staticmethod
    def query_with_jwt(endpoint: str, query: str, token: str, named_graph: str = None):
        """Query a SPARQL endpoint with JWT token for authorization."""
        sparql = SPARQLWrapper2(endpoint)
        sparql.addParameter("default-graph-uri", named_graph)
        sparql.setQuery(query)
        sparql.setReturnFormat(JSON)
        sparql.addCustomHttpHeader("Authorization", f"Bearer {token}")
        try:
            return sparql.query().bindings
        except Exception as e:
            print(f"An error occurred: {e}")
            return None
