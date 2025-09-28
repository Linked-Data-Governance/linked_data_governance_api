import json
from parsimonious.grammar import Grammar
from parsimonious.nodes import Node, NodeVisitor
from rdflib import Graph, Namespace, RDF, URIRef, BNode, Literal, XSD, QB, Variable
import hashlib
from pylindas.lindas.namespaces import CUBE
from dataclasses import dataclass
from copy import deepcopy
from csv_mapping import Mapping
from typing import Union, List, Tuple, Dict, Optional
import numpy as np
import random
import string

RDFTerm = Union[URIRef, BNode, Literal, Variable]


@dataclass
class Policy(NodeVisitor):
    """A class used to handle the policies and constraints for data processing."""
    policies: str
    """The policies to be applied."""
    mapping: Mapping
    """The mapping data needed to transform the csv data into RDF data."""
    d: int = 5
    """The maximum limit for the number of outgoing sensitive edges. The value of d depend on the RDF data."""
    epsilon: float = 1.0
    """The privacy parameter. Small epsilon (0 or 0.001) means more privacy but the noise is more important. The result will not be really precise. Large epsilon means less privacy and less noise added to the results."""
    anonymize_object: bool = False
    """A flag to indicate whether to anonymize the object of the triples. Default is False. Some Times to not allow some privacy attacks, we need to anonymize the object of the triples. It depends on the data."""

    def __post_init__(self):
        if self.mapping is None:
            raise ValueError("Mapping is required")

    def defineGrammar(self) -> Grammar:
        """
        Defines the grammar for parsing policy specifications.

        This function creates a grammar using the Parsimonious library to parse policy specifications.
        The grammar includes rules for defining policies, constraints, actions, generalization specifications,
        and statistical definitions.

        Returns:
            Grammar: A Parsimonious Grammar object that can be used to parse policy specifications.

        Grammar Rules:
            - policies: A collection of one or more policy definitions.
            - policy: Defines a single policy with a name, description, columns, constraints, actions, and optional generalization specifications or stats.
            - name: The name of the policy.
            - description: A textual description of the policy.
            - columns: Specifies the columns involved in the policy.
            - constraint: Defines a constraint violation condition with an operator and a value.
            - action: Specifies the action to be taken (e.g., anonymize, generalize, delete).
            - generalize_action: Defines a generalization specification with columns and replacement rules.
            - stats: Defines statistical functions and their associated columns.

        Example:
            policy_grammar = self.defineGrammar()
            tree = policy_grammar.parse(policy_specification)
        """
        policy_grammar = Grammar(
            r"""
            policies = (policy)+
            policy = "Define Policy:" ws name ws description ws columns ws constraint ws action (ws generalize_action)? ws stats? ws
            name = ~"[^\\s{},:]+"            
            description = "description:" ws ~"((?!columns:)[\\s\\S])*"
            columns = "columns:" ws col_names
            col_names = col_name ("," ws col_name)*	
            col_name = ~"((?!:|{|}|,)[a-zA-Z0-9_\\w ])+"
            constraint = "constraint violation:" ws "obs" ws operator ws digit
            operator = "<=" / ">=" / "!=" / "<" / ">" / "="
            digit = ~"[0-9]+"
            action = "action:" ws action_type
            action_type = "anonymize" / "generalize" / "delete"
            
            # Aggregate Action
            generalize_action = "generalization_specification:" ws "{" ws generalization_specs ws "}"
            generalization_specs = (generalization_spec (ws "," ws generalization_spec)*)?
            generalization_spec = "{" ws generalization_columns ws replacement_section ws "}"
            generalization_columns = "columns:" ws col_names
            replacement_section = "replacements:" ws "{" replacement_pairs "}" (ws rest_of_values)?
            replacement_pairs = original_value ":" ws new_value ("," ws original_value ":" ws new_value)*
            original_value = ~"((?!(:|{|}|,))[a-zA-Z0-9_\\w ])+" 
            new_value = ~"((?!(:|{|}|,))[a-zA-Z0-9_\\w ])+"
            rest_of_values = "rest_of_values:" ws new_value

            # Stats Section
            stats = "Define Stats:" ws "{" ws stat ("," ws stat)* ws "}"
            stat = "{" ws columns_stat ws function ws "}"
            columns_stat = "columns:" ws "{" ws col_stat ("," ws col_stat)* ws "}"
            col_stat = col_name ":" ws (digit / original_value)
            function = "function:" ws func_type
            func_type = "count" / "avg" / "sum" / "min" / "max"

            ws = ~"\\s*"
            """
        )

        return policy_grammar

    def parsePolicy(self) -> Node | dict:
        """Parses the policy specification using a defined grammar."""
        try:
            policyspec = self.policies
            grammar = self.defineGrammar()
            tree = grammar.parse(policyspec.strip())
            return tree
        except Exception as e:
            return {"error": f"Error parsing policy: {str(e)}"}

    def transform_walk_tree_to_json(self, walk_tree: str) -> dict:
        """
        Transforms a walk tree string into a JSON object.

        Args:
            walk_tree (str): The walk tree string to be transformed.

        Returns:
            dict: The JSON object representation of the walk tree.
        """

        output = json.dumps(walk_tree, indent=2)
        return json.loads(output)

    def verify_action_type(self, output_from_walk_tree_policy_in_json: dict) -> dict:
        """
        Verifies the validity of the action types specified in the policy.

        This function ensures that:
        - The "generalize" action must have a "generalization_specification".
        - The "anonymize" and "delete" actions must not have a "generalization_specification".
        - The action type must be one of "generalize", "anonymize", or "delete".

        Args:
            output_from_walk_tree_policy_in_json (dict): A dictionary containing the parsed policy definitions.

        Returns:
            dict: A dictionary containing an "error" key with a descriptive message if any of the above conditions are violated.
                  Returns an empty dictionary if all conditions are satisfied.

        Example:
            output = policy.verify_action_type(walk_tree_policy_json)
            if "error" in output:
                print(output["error"])
        """
        for policy in output_from_walk_tree_policy_in_json["policies"]:
            if (
                policy["action"] == "generalize"
                and policy["generalization_specification"] is None
            ):
                return {"error": "Generalization action requires a generalization specification"}

            if (
                policy["action"] == "anonymize" or policy["action"] == "delete"
            ) and policy["generalization_specification"]:
                return {
                    "error": "anonymize and delete actions cannot have generalization specification"
                }
            if policy["action"] not in ["generalize", "anonymize", "delete"]:
                return {"error": "action type must be either generalize, anonymize or delete"}

    def verify_columns(self, walk_tree_policy_json: dict) -> dict:
        """
        Verifies the validity of the columns specified in the policy and stats sections.

        This function ensures that:
        - All columns in the generalization specification are present in the policy columns.
        - All columns in the stats section are present in the CSV data.
        - All columns in the policy are present in the CSV data.

        Args:
            walk_tree_policy_json (dict): A dictionary containing the parsed policy and stats definitions.

        Returns:
            dict: A dictionary containing an "error" key with a descriptive message if any of the above conditions are violated.
                  Returns an empty dictionary if all conditions are satisfied.
        """

        policy_columns = []
        for policy in walk_tree_policy_json["policies"]:
            policy_columns.extend(policy["columns"])
            if policy.get("generalization_specification", None) is not None:
                for agg_spec in policy["generalization_specification"]:
                    if not set(agg_spec["columns"]).issubset(set(policy_columns)):
                        return {
                            "error": "columns in generalization specification must be present in the policy columns"
                        }

        if walk_tree_policy_json.get("stats", None) is not None:
            for stat in walk_tree_policy_json["stats"]:
                stats_columns = set(stat["columns"].keys())
                if not stats_columns.issubset(set(self.mapping.csv_data.columns)):
                    return {
                        "error": "columns in the stats must be present in the csv data"
                    }

        if not set(policy_columns).issubset(set(self.mapping.csv_data.columns)):
            return {"error": "columns in the policy must be present in the csv data"}

    def perform_action_on_data(
        self, walk_tree_policy_json: dict, raw_rdf_graph: Graph
    ) -> Graph:
        """
        Perform actions on data based on the provided policy JSON.
        This method processes the data according to the policies specified in the
        `walk_tree_policy_json` dictionary. It supports actions such as aggregation,
        deletion, and anonymization of data based on constraints defined in the policies.

        Args:
            walk_tree_policy_json (dict): A dictionary containing policy definitions.
            raw_rdf_graph (Graph): The initial RDF graph to be processed.
        Returns:
            Graph: The resulting RDF graph after applying the policies.
        """

        # let's get all the prefix from raw_rdf_graph
        obs_prefix = ""
        obs_prefix_uri = ""
        cube_prefix = ""
        raw_rdf_graph = deepcopy(raw_rdf_graph)

        for prefix, uri in raw_rdf_graph.namespaces():
            if ".ld.admin.ch/" in str(uri):
                obs_prefix = prefix
                obs_prefix_uri = str(uri)
            if str(CUBE) == str(uri):
                cube_prefix = prefix

        # we consider that the URI has the same name as the column in the csv data
        # we get the statistics from the csv data - the utility policies
        utility_policies: List[str] = []
        utility_policies_graphs: List[Graph] = []
        privacy_policies: List[str] = []
        privacy_policies_graphs: List[Graph] = []
        utility_policies_aggregate_queries: Dict[str, str] = {}
        stats_dimensions_predicates_and_values: Dict[str, str] = {}
        prefix_uri_dict: Dict[str, URIRef] = {
            prefix: uri for prefix, uri in raw_rdf_graph.namespaces()}
        prefix_uri_dict["stat"] = Namespace("http://statistical_summary.org/")
        prefix_uri_dict["qb4o"] = URIRef("http://purl.org/qb4olap/cubes#")
        policies_columns_uri = []

        # We bind the prefixes to the raw_rdf_graph
        for prefix, uri in prefix_uri_dict.items():
            raw_rdf_graph.bind(prefix, uri, override=True)

        # We anonymize the observations URI because all the key dimension contains some information about the individuals
        raw_rdf_graph, uri_mappings = self.anonymize_cube_observations(
            raw_rdf_graph, prefix_uri_dict)

        # We process the statistics to get the privacy policies and the utility policies
        # Future Work: Use langchain RDFLib or OntotextGraphDB to transform natural language query to SPARQL query, because utility policy canbe complex to write in SPARQL
        # Future Work: Plus refer on the LLM SPARQL Query Generation : https://arxiv.org/abs/2410.06062
        for stats in walk_tree_policy_json["stats"]:
            columns = stats["columns"]
            func = stats["function"]

            where_conditions = []
            for col, val in columns.items():
                stats_dimensions_predicates_and_values[col] = val
                val_str = ""
                if isinstance(val, int):
                    val_str = f'"{val}"^^xsd:integer'
                elif isinstance(val, float):
                    val_str = f'"{val}"^^xsd:float'
                else:
                    val_str = f'"{val}"'

                where_conditions.append(f"{obs_prefix}:{col} {val_str} ;")

            if where_conditions:
                # remove the last semicolon
                where_conditions[-1] = where_conditions[-1].rstrip(";")

            # Let's now assemble the WERE block
            where_block = "\n       ".join(where_conditions)
            if func == "count":
                up_agg_query = f"""
                SELECT (COUNT(*) AS ?cnt)
                WHERE {{
                        ?s rdf:type {cube_prefix}:Observation ;
                        {where_block} .
                }}
                """
                utility_policies_aggregate_queries[up_agg_query] = "count"

                utility_policies.append(f"""
                SELECT ?s ?p ?o
                WHERE {{
                        ?s rdf:type {cube_prefix}:Observation ;
                        {where_block} ;
                        ?p ?o .
                        FILTER (?p != rdf:type) .
                }}
                """)

            if func == "avg":
                # more complex. We only keep count. If we want to compute the sum, avg, etc. we need to recode the value into number
                pass

        # let's run the utility queries
        for up in utility_policies:
            ug = Graph()
            for prefix, uri in prefix_uri_dict.items():
                ug.bind(prefix, uri, override=True)

            # let's get the result as a graph
            res = raw_rdf_graph.query(up)
            for row in res:
                ug.add((row.s, RDF.type, CUBE.Observation))
                ug.add((row.s, row.p, row.o))
                for pred, obj in raw_rdf_graph.predicate_objects(row.s):
                    ug.add((row.s, pred, obj))

            utility_policies_graphs.append(ug)

        # We treat the policies columns to get the URI of each columns.
        for policy in walk_tree_policy_json["policies"]:
            policy_columns = policy["columns"]
            policies_columns_uri = [
                URIRef(f"{obs_prefix_uri}{col}") for col in policy_columns
            ]

        # We project the graph to reduce the sensitivity of the query
        policies_columns_uri = set(policies_columns_uri)
        projected_edges = self.project_TQL(
            graph=raw_rdf_graph, D=self.d, QL=policies_columns_uri, edge_ordering=None)
        projected_graph = Graph()
        for prefix, uri in prefix_uri_dict.items():
            projected_graph.bind(prefix, uri, override=True)

        # We constructed the projected graph
        for s, p, o in projected_edges:
            projected_graph.add((s, p, o))

        raw_rdf_graph = projected_graph

        # We apply Laplace mechanism to the raw rdf graph, to get the values of the query with some noise before applying the anonymization
        for up_agg_query, func_type in utility_policies_aggregate_queries.items():
            res = raw_rdf_graph.query(up_agg_query)
            for row in res:
                value_with_noise = self.laplace_mechanism(
                    query_result=float(row.cnt), epsilon=self.epsilon, sensitivity=self.d**2)
                # Then we summarize the statistics
                summary_graph = self.qb4olap_representation(
                    dimensions_predicates=stats_dimensions_predicates_and_values, aggregate_function=func_type, differential_privacy_value=value_with_noise)
                raw_rdf_graph += summary_graph

        # let's now process the policies, to get the privacy policies

        for policy in walk_tree_policy_json["policies"]:
            policy_columns = policy["columns"]
            operator = policy["constraint"]["obs"]["operator"]
            constraint_value = policy["constraint"]["obs"]["value"]

            select_vars = " ".join([f"?{col}" for col in policy_columns])
            triples = "\n   ".join(
                [f"?s {obs_prefix}:{col} ?{col} ." for col in policy_columns])
            group_by = " ".join([f"?{col}" for col in policy_columns])
            having = f"HAVING (COUNT(*) {operator} {constraint_value})"
            query = f"""
            SELECT ?s {select_vars} (COUNT(*) AS ?cnt)
            WHERE {{
                ?s rdf:type {cube_prefix}:Observation .
                   {triples}
            }}
            GROUP BY {group_by}
            {having}
            """

            privacy_policies.append(query)

            for pp in privacy_policies:
                ppg = Graph()
                res = raw_rdf_graph.query(pp)
                for prefix, uri in prefix_uri_dict.items():
                    ppg.bind(prefix, uri, override=True)
                for row in res:
                    ppg.add((row.s, RDF.type, CUBE.Observation))
                    for col in policy_columns:
                        ppg.add(
                            (row.s, URIRef(f"{obs_prefix_uri}{col}"), row[col]))
                    for pred, obj in raw_rdf_graph.predicate_objects(row.s):
                        ppg.add((row.s, pred, obj))

                privacy_policies_graphs.append(ppg)

            if policy["action"] == "anonymize":
                for ppg in privacy_policies_graphs:
                    # We pass raw_rdf_graph by reference, so we can modify it directly within the function, raw_rdf_graph is PASSED BY REFERENCE
                    self.anonymize_optimized(
                        ppg, utility_policies_graphs, raw_rdf_graph)
                # We clear the privacy policies graphs because it's only depend on the corresponding policy but the utility policies is on the stats level
                privacy_policies_graphs.clear()

            if policy["action"] == "generalize":
                # The object value has to be generalized
                for generalization_spec in policy["generalization_specification"]:
                    generalized_columns = generalization_spec["columns"]
                    replacement_pairs = generalization_spec["replacements"]
                    rest_of_values = generalization_spec.get(
                        "rest_of_values", None)
                    for gc in generalized_columns:
                        for org_value, rpl_value in replacement_pairs.items():
                            org_value = f"'{org_value}'" if "http" not in rpl_value else f"<{org_value}>"
                            rpl_value = URIRef(
                                rpl_value) if "http" in rpl_value else Literal(rpl_value)
                            query = f"""
                            SELECT ?s ?p ?o
                            WHERE {{
                                ?s rdf:type {cube_prefix}:Observation ;
                                    ?p ?o .
                                
                                FILTER (?p = {obs_prefix}:{gc} && ?o = {org_value})
                            }}
                            """
                            res = raw_rdf_graph.query(query)
                            for row in res:
                                raw_rdf_graph.remove((row.s, row.p, row.o))
                                raw_rdf_graph.add((row.s, row.p, rpl_value))

                    if rest_of_values:
                        rest_of_values = URIRef(
                            rest_of_values) if "http" in rest_of_values else Literal(rest_of_values)
                        for col in generalized_columns:
                            replacement_values = set(
                                replacement_pairs.values())
                            replacement_values = [
                                f"<{val}>" if "http" in val else f'"{val}"' for val in replacement_values]
                            object_vars = ["".join(random.choices(
                                string.ascii_letters, k=3)) for _ in range(len(generalized_columns))]
                            filter_part = "\n".join(
                                [f"{obs_prefix}:{col} ?{object_vars[i]} ;" for i, col in enumerate(generalized_columns)])
                            object_filter = ""
                            for obj_var in object_vars:
                                for val in replacement_values:
                                    object_filter += "\n" + \
                                        f"?{obj_var} != {val} &&"
                            query = f"""
                            SELECT ?s ?p ?o
                            WHERE {{
                                ?s rdf:type {cube_prefix}:Observation ;
                                    {filter_part}
                                    ?p ?o .
                                
                                FILTER (?p = {obs_prefix}:{col})
                                FILTER (
                                    {object_filter.rstrip("&&")}
                                )
                            }}
                            """
                            res = raw_rdf_graph.query(query)
                            for row in res:
                                raw_rdf_graph.remove((row.s, row.p, row.o))
                                raw_rdf_graph.add(
                                    (row.s, row.p, rest_of_values))

            if policy["action"] == "delete":
                for ppg in privacy_policies_graphs:
                    for s, p, o in ppg:
                        raw_rdf_graph.remove((s, p, o))

                privacy_policies_graphs.clear()

        # We validate the policy graphs against the raw rdf graph
        for ppg in privacy_policies_graphs:
            if self.validate_graph(ppg, raw_rdf_graph, uri_mappings):
                raise Exception(
                    "Raw RDF graph contains sensitive triples that has to be anonymized.")

        return raw_rdf_graph

    def anonymize_cube_observations(self, graph: Graph, obs_prefix_uri_dict: Dict[str, URIRef]) -> Graph:
        """
        Anonymizes the URIs of cube:Observation subjects in the given RDF graph.

        This function replaces the URIs of cube:Observation subjects with anonymized URIs.
        The anonymized URIs are generated by hashing the last part of the original URIs.

        Args:
            graph (Graph): The RDF graph containing cube:Observation subjects to be anonymized.
            obs_prefix_uri_dict (Dict[str, URIRef]): A dictionary mapping prefixes to their corresponding URIs.

        Returns:
            Graph: A new RDF graph with anonymized cube:Observation subjects and the mapping of original URIs to anonymized URIs.
        """
        # Create a copy of the graph to avoid modifying while iterating
        new_graph = Graph()
        for prefix, uri in obs_prefix_uri_dict.items():
            new_graph.bind(prefix, uri, override=True)

        # Dictionary to track URI mappings (original -> anonymized)
        uri_mappings = {}

        # Let's identify all cube:Observation subjects and create anonymized URIs
        for s, p, o in graph.triples((None, RDF.type, CUBE.Observation)):
            if isinstance(s, URIRef):
                # Extract the base part and the last part of the URI
                uri_parts = str(s).split('/')
                base_uri = '/'.join(uri_parts[:-1]) + '/'
                last_part = uri_parts[-1] + "".join(random.choices(
                    string.ascii_letters + string.digits, k=5))

                # Create a hash of the last part
                hashed_value = hashlib.sha256(last_part.encode()).hexdigest()

                # Create new URI with the hashed value
                new_uri = URIRef(base_uri + hashed_value)

                # Store the mapping
                uri_mappings[s] = new_uri

        # Let's replace all subjects and objects using the mappings
        for s, p, o in graph:
            new_s = uri_mappings.get(s, s)
            new_o = uri_mappings.get(o, o)

            # Add the triple with potentially replaced subject and/or object
            new_graph.add((new_s, p, new_o))

        return new_graph, uri_mappings

    def check_subject(self, graph_to_anonymize: Graph, triple: Tuple[RDFTerm, RDFTerm, RDFTerm]) -> bool:
        """
        Checks if the subject of the given triple is either an object of another triple 
        or the subject of another distinguished triple in the graph to be anonymized.

        Args:
            graph_to_anonymize (Graph): The RDF graph containing the triples to be checked.
            triple (Tuple[RDFTerm, RDFTerm, RDFTerm]): The triple (subject, predicate, object) to check.

        Returns:
            bool: True if the subject is an object of another triple or the subject of another 
                  distinguished triple, False otherwise.

        The function performs the following checks:
        1. Verifies if the subject of the given triple is used as an object in another triple.
        2. Verifies if the subject is the subject of another distinguished triple in the graph 
           that is not structurally equivalent to the given triple.
        """
        s, p, o = triple
        # Check if the subject is an object of another triple
        if list(graph_to_anonymize.triples((None, None, s))):
            return True
        # Check if the subject is the subject of another distinguished triple
        for _, pred, obj in graph_to_anonymize.triples((s, None, None)):
            if (s, pred, obj) != (s, p, o):
                return True
        return False

    def check_object(self, policy_graph: Graph, triple: Tuple[RDFTerm, RDFTerm, RDFTerm]) -> bool:
        """
        Checks if the object of the given triple is either a subject of another triple 
        or the object of another distinguished triple in the policy graph.
        Args:
            policy_graph (Graph): The RDF graph containing the policy triples.
            triple (Tuple[RDFTerm, RDFTerm, RDFTerm]): The triple (subject, predicate, object) to check.
        Returns:
            bool: True if the object is a subject of another triple or the object of another 
                distinguished triple, False otherwise.
        """

        s, p, o = triple
        # let's verify if the object is a subject of another triple and also if the object if the object of another distinguished triple from s,p,o
        if list(policy_graph.triples((o, None, None))):
            # o is the subject of another triple
            return True
        for sub, pred, _ in policy_graph.triples((None, None, o)):
            if (sub, pred, o) != (s, p, o):
                # o is the object of another distinguished triple
                return True

        return False

    def is_structurally_equivalent(self, t1: Tuple[RDFTerm, RDFTerm, RDFTerm],
                                   t2: Tuple[RDFTerm, RDFTerm, RDFTerm]) -> Optional[Dict[Variable, RDFTerm]]:
        """
        Check if two RDF triples are structurally equivalent.

        This function compares two RDF triples and determines if they are structurally equivalent.
        Structural equivalence means that the triples have the same structure, and variables in one
        triple can be consistently substituted to match the other triple. This is useful for inference attacks.
        Function requirements: The value of the triplets must be transformed into a RDF Variable except for the predicate.

        Args:
            t1 (Tuple[RDFTerm, RDFTerm, RDFTerm]): The first RDF triple to compare.
            t2 (Tuple[RDFTerm, RDFTerm, RDFTerm]): The second RDF triple to compare.

        Returns:
            Optional[Dict[Variable, RDFTerm]]: A dictionary representing the substitution mapping
            from variables in one triple to terms in the other triple if they are structurally
            equivalent. Returns None if the triples are not structurally equivalent.

        Example:
            t1 = (Variable('x'), RDF.type, CUBE.Observation)
            t2 = (URIRef('http://example.org/obs1'), RDF.type, CUBE.Observation)

            result = is_structurally_equivalent(t1, t2)
            # result -> {Variable('x'): URIRef('http://example.org/obs1')}
        """
        substitution = {}
        for a, b in zip(t1, t2):
            if isinstance(a, Variable):
                if a in substitution:
                    if substitution[a] != b:
                        return None  # Conflict in substitution
                else:
                    substitution[a] = b
            elif isinstance(b, Variable):
                if b in substitution:
                    if substitution[b] != a:
                        return None
                else:
                    substitution[b] = a
            else:
                if a != b:
                    return None
        return substitution

    def anonymize(self, privacy_policy_graph: Graph, utility_policies_graphs: List[Graph], graph_to_anonymize: Graph) -> Graph:
        """
        Anonymizes the RDF graph based on privacy and utility policies.

        This function processes the RDF graph to anonymize sensitive data while preserving utility
        based on the provided privacy and utility policies. It ensures that the graph adheres to
        privacy constraints and prevents inference attacks.

        Args:
            privacy_policy_graph (Graph): The RDF graph containing privacy policies.
            utility_policies_graphs (List[Graph]): A list of RDF graphs containing utility policies.
            graph_to_anonymize (Graph): The RDF graph to be anonymized.

        Returns:
            Graph: The anonymized RDF graph.

        The function performs the following steps:
        1. Identifies the `cube:ObservationSet` URI in the graph to anonymize.
        2. Iterates over triples in the privacy policy graph.
        3. Checks for structural equivalence between privacy and utility policies to prevent inference attacks.
        4. Anonymizes the subject of triples if they are part of the utility policies.
        5. Anonymizes both the subject and object of triples if they do not affect utility queries.
        6. Updates the `cube:ObservationSet` to reflect anonymized subjects.
        """

        cube_observationSet_uri = graph_to_anonymize.value(
            predicate=RDF.type, object=CUBE.ObservationSet)
        for s, p, o in privacy_policy_graph:
            pred_obj = graph_to_anonymize.predicate_objects(s)
            c = True
            for utility_policy_graph in utility_policies_graphs:
                for _, u_p, _ in utility_policy_graph.triples((None, None, None)):
                    # We need to prevent infer attacks, the attacker can try to make different substitution to guess the subject
                    if self.is_structurally_equivalent((Variable("x"), p, Variable("y")), (Variable("a"), u_p, Variable("b"))) is not None:
                        c = False
                        # We use data dependent approach - here we only anonymize the subject and not the object to preserve the utility
                        for pred, obj in list(pred_obj):
                            graph_to_anonymize.remove((s, pred, obj))
                            if self.anonymize_object == False:
                                graph_to_anonymize.add((BNode(), pred, obj))
                            else:
                                graph_to_anonymize.add(
                                    (BNode(), pred, BNode()))
                        if s in list(graph_to_anonymize.objects(cube_observationSet_uri, CUBE.observation)):
                            graph_to_anonymize.remove(
                                (cube_observationSet_uri, CUBE.observation, s))
                            graph_to_anonymize.add(
                                (cube_observationSet_uri, CUBE.observation, BNode()))
                        break
                if c == False:
                    break

            if c:
                # We anonymize the subject and the object because the privacy triple doesn't affect the utility query
                for pred, obj in pred_obj:
                    graph_to_anonymize.remove((s, pred, obj))
                    graph_to_anonymize.add((BNode(), pred, BNode()))

        return graph_to_anonymize

    def anonymize_optimized(self, privacy_policy_graph: Graph, utility_policies_graphs: List[Graph], graph_to_anonymize: Graph) -> Graph:
        """
        Optimized version of anonymize function.
        Applies anonymization rules efficiently using indexed structures and batch operations.
        """

        # Prepare utility graph predicates (to avoid inference attacks)
        utility_predicates = set()
        for g in utility_policies_graphs:
            utility_predicates.update(p for _, p, _ in g)

        # Pre-indexing predicates/objects by subject
        subj_index: Dict[URIRef, List] = {}
        for s, p, o in graph_to_anonymize:
            if s not in subj_index:
                subj_index[s] = []
            subj_index[s].append((p, o))

        # Getting the observationSet
        cube_observationSet_uri = graph_to_anonymize.value(
            predicate=RDF.type, object=CUBE.ObservationSet)

        # Grouping of deletions and additions to be applied
        to_remove = set()
        to_add = set()

        for s, p, o in privacy_policy_graph:
            related_triples = subj_index.get(s, [])
            is_sensitive = False

            # We check if there is a predicate in common with one of the utility policies
            if p in utility_predicates:
                is_sensitive = True

            if is_sensitive:
                # Preserve object structure (if necessary), anonymize subject only
                for pred, obj in related_triples:
                    to_remove.add((s, pred, obj))
                    if self.anonymize_object:
                        to_add.add((BNode(), pred, BNode()))
                    else:
                        to_add.add((BNode(), pred, obj))

                # Replace the cube:ObservationSet
                if cube_observationSet_uri:
                    if (cube_observationSet_uri, CUBE.observation, s) in graph_to_anonymize:
                        to_remove.add(
                            (cube_observationSet_uri, CUBE.observation, s))
                        to_add.add((cube_observationSet_uri,
                                    CUBE.observation, BNode()))

            else:
                # We anonymize : subject and object
                for pred, obj in related_triples:
                    to_remove.add((s, pred, obj))
                    to_add.add((BNode(), pred, BNode()))

        # Application of modification on graph
        for triple in to_remove:
            graph_to_anonymize.remove(triple)
        for triple in to_add:
            graph_to_anonymize.add(triple)

        return graph_to_anonymize

    def project_TQL(self, graph: Graph, D: int, QL: List[URIRef], edge_ordering=None):
        """
        Apply TQL projection to the RDF graph.

        Args:
            graph: A list of edges, each edge being a tuple (v, l, w)
                where v and w are node identifiers (for example URIs or strings)
                and l is the label of the edge.
            D: The maximum limit for the number of outgoing sensitive edges (labels in QL) per nodes
            QL: A set of sensitive labels, for example {“sensitiveProp”}.
            edge_ordering: (Optional) A function that, based on the graph, returns a
                        ordered list of edges. If None, a lexicographical order is used.

        Returns:
            A new list of edges corresponding to the projected graph (subgraph of G)
            where, for each node, the number of outgoing edges whose label is in QL
            is bounded by D.
        """
        # We fetch all the nodes present in the graph
        nodes = set()
        for v, l, w in graph:
            nodes.add(v)
            nodes.add(w)

        # We initialize a counter for each node (we count only the sensitive labels)
        counter = {v: 0 for v in nodes}

        # Arrangement of edges: if no function is provided, the lexicographical order is used
        if edge_ordering is None:
            ordered_edges = sorted(graph, key=lambda e: (e[0], e[1], e[2]))
        else:
            ordered_edges = edge_ordering(graph)

        projected_edges = []
        for edge in ordered_edges:
            v, l, w = edge
            if l in QL:
                # If the label is sensitive, the edge is only added if the counter for v is less than D
                if counter[v] < D:
                    projected_edges.append(edge)
                    counter[v] += 1
                # Otherwise, we ignore the edge to respect the boundary marker
            else:
                # If the label is not sensitive, the edge is added without constraint
                projected_edges.append(edge)
        return projected_edges

    def laplace_mechanism(self, query_result: float, epsilon: float, sensitivity: float) -> float:
        """
        Applique le mécanisme de Laplace pour obtenir une réponse différemment privée.

        Args:
            query_result (float): Le résultat exact de la requête sur le graphe projeté.
            epsilon (float): Le paramètre de confidentialité. Epsilon très petit signifie plus de confidentialité (0 ou 0.001)
            La probabilité de sortie du mécanisme diffère très peu lorsqu'un individu est ajouté ou supprimé. Donc le bruit ajouté est plus important, cela 
            dégrade la précision des résultats.
            Lorsque Epsilon est graph (5 ou 10) signifie moins de confidentialité (faible protection de la vie privée). Moins de bruit ajouté aux résultats préserve mieux l'exactitude des résultats.
            Un attaquant peut avec plus de certitude déterminer si un individu est dans le jeu de données.
            sensitivity (float): La sensibilité globale de la requête. Une sensitivité de 1 signifie que le résultat de la requête change d'au plus 1 lorsqu'un changement minimal est apporté au graphe

        Returns:
            float: Le résultat bruité.
        """
        noise = np.random.laplace(0, sensitivity / epsilon)
        return query_result + noise

    def qb4olap_representation(self, dimensions_predicates: Dict[str, str], aggregate_function: str, differential_privacy_value: float) -> Graph:
        """
        Generates a qb4olap representation graph based on the provided dimensions predicates, aggregate function, and differential privacy value.
        The purpose is to generate statistical summaries.
        Args:
            dimensions_predicates (Dict[str, str]): A dictionary where keys are dimension predicates and values are their corresponding uri values.
            aggregate_function (str): The aggregate function to be used (e.g., "count").
            differential_privacy_value (float): The differential privacy value to be used in the graph.
        Returns:
            Graph: An RDFLib Graph object representing the qb4olap structure.
        """
        qb4olap_graph = Graph()
        namespace_manager = qb4olap_graph.namespace_manager
        stat_ns = Namespace("http://statistical_summary.org/")
        qb = Namespace("http://purl.org/linked-data/cube#")
        qb4o = Namespace("http://purl.org/qb4olap/cubes#")
        schema = Namespace("http://schema.org/")
        namespace_manager.bind("stat", stat_ns)
        namespace_manager.bind("qb", qb)
        namespace_manager.bind("qb4o", qb4o, override=True)
        namespace_manager.bind("schema", schema, override=True)
        qb4olap_graph.namespace_manager = namespace_manager
        obs_value = "obs_" + \
            "".join(random.choices(string.ascii_letters + string.digits, k=10))

        summary_cube_dataset_value = "summary_cube_dataset_" + \
            "".join(random.choices(string.ascii_letters + string.digits, k=10))
        summary_cube_define_structure_value = "summary_cube_dsd_" + \
            "".join(random.choices(string.ascii_letters + string.digits, k=10))
        summary_cube_define_structure = stat_ns[summary_cube_define_structure_value]
        summary_cube_dataset = stat_ns[summary_cube_dataset_value]
        qb4olap_graph.add((summary_cube_dataset, RDF.type, qb.Dataset))
        qb4olap_graph.add((summary_cube_dataset, qb.structure,
                          summary_cube_define_structure))
        qb4olap_graph.add((summary_cube_define_structure,
                          RDF.type, qb.DataStructureDefinition))

        for dim_pred, _ in dimensions_predicates.items():
            component_value = "comp_"+dim_pred.upper()
            qb4olap_graph.add((summary_cube_define_structure,
                              qb.component, stat_ns[component_value]))
            qb4olap_graph.add(
                (stat_ns[component_value], RDF.type, qb.ComponentSpecification))
            qb4olap_graph.add(
                (stat_ns[component_value], qb.dimension, stat_ns[dim_pred]))

        if aggregate_function == "count":
            compCount_value = "compCount_" + \
                "".join(random.choices(
                    string.ascii_letters + string.digits, k=10))
            qb4olap_graph.add((summary_cube_define_structure,
                              qb.component, stat_ns[compCount_value]))
            qb4olap_graph.add(
                (stat_ns[compCount_value], RDF.type, qb.ComponentSpecification))
            qb4olap_graph.add(
                (stat_ns[compCount_value], qb4o.measure, stat_ns["count"]))
            qb4olap_graph.add(
                (stat_ns[compCount_value], qb4o.aggregationFunction, qb4o.Count))
            qb4olap_graph.add((stat_ns[obs_value], stat_ns["count"], Literal(
                differential_privacy_value, datatype=XSD.float)))

        qb4olap_graph.add((stat_ns[obs_value], RDF.type, qb.Observation))
        qb4olap_graph.add(
            (stat_ns[obs_value], qb.dataSet, summary_cube_dataset))

        for dim_pred, dim_pred_value in dimensions_predicates.items():
            if isinstance(dim_pred_value, str) and "http" in dim_pred_value:
                qb4olap_graph.add(
                    (stat_ns[obs_value], stat_ns[dim_pred], URIRef(dim_pred_value)))
            else:
                qb4olap_graph.add(
                    (stat_ns[obs_value], stat_ns[dim_pred], Literal(dim_pred_value)))

        return qb4olap_graph

    def validate_graph(self, raw_rdf_graph: Graph, policy_graph: Graph, uri_mappings: dict) -> bool:
        """
        Validate the RDF graph against the policy graph.

        Args:
            raw_rdf_graph (Graph): The RDF graph to be validated which is the result of a set of actions define in the policy.
            policy_graph (Graph): The RDF graph containing all the triples that has to be anonyize.
            uri_mappings (dict): A dictionary containing the mapping of original URIs to anonymized URIs.

        Returns:
            bool: True if the validation is successful, False otherwise.
        """
        # We don't consider the header of the 2 graphs only the observation
        raw_rdf_graph_without_header = Graph()
        policy_graph_without_header = Graph()
        for s, p, o in raw_rdf_graph.triples((None, RDF.type, CUBE.Observation)):
            raw_rdf_graph_without_header.add((uri_mappings.get(s, s), p, o))
        for s, p, o in policy_graph.triples((None, RDF.type, CUBE.Observation)):
            policy_graph_without_header.add((uri_mappings.get(s, s), p, o))

        # intersection of the two graphs
        common_triples = raw_rdf_graph_without_header & policy_graph_without_header
        if len(common_triples) == 0:
            return True
        return False

    def visit_policies(self, node, visited_children):
        """Process all policies."""
        policies = []
        stats = None
        for child in visited_children:
            if isinstance(child, dict):  # Ensure we process only dicts
                if "stats" in child:  # If the entry contains "stats", store separately
                    stats = child["stats"]
                    del child["stats"]  # Remove "stats" from policy
                policies.append(child)

        return {"policies": policies, "stats": stats}

    def visit_policy(self, node, visited_children):
        """Process a single policy."""
        (
            _,
            _,
            name,
            _,
            description,
            _,
            columns,
            _,
            constraint,
            _,
            action,
            aggregate,
            _,
            stats,
            _
        ) = visited_children

        return {
            "name": name,
            "description": description,
            "columns": columns,
            "constraint": constraint,
            "action": action,
            "generalization_specification": aggregate[0][1] if aggregate else None,
            "stats": stats[0] if stats else None
        }

    def visit_name(self, node, visited_children):
        """Process the policy name."""
        return node.text.strip()

    def visit_description(self, node, visited_children):
        """Process the policy description."""
        return node.text.strip()

    def visit_columns(self, node, visited_children):
        """Process the columns."""
        _, _, col_names = visited_children
        return col_names

    def visit_col_names(self, node, visited_children):
        """Process the column names."""
        first_col, rest_cols = visited_children
        return [first_col] + [item for _, _, item in rest_cols]

    def visit_col_name(self, node, visited_children):
        """Process a single column name."""
        return node.text.strip()

    def visit_constraint(self, node, visited_children):
        """Process the constraint."""
        _, _, _, _, operator, _, digit = visited_children
        return {"obs": {"operator": operator, "value": digit}}

    def visit_operator(self, node, visited_children):
        """Extract the operator"""
        return node.text.strip()

    def visit_digit(self, node, visited_children):
        """Extract the value"""
        return int(node.text.strip())

    def visit_action(self, node, visited_children):
        """Process the action."""
        _, _, action_type = visited_children
        return action_type

    def visit_action_type(self, node, visited_children):
        """Extract the action type."""
        return node.text.strip()

    def visit_generalize_action(self, node, visited_children):
        """Process aggregate action."""
        _, _, _, _, aggregate_specs, _, _ = visited_children
        return aggregate_specs

    def visit_generalization_specs(self, node, visited_children):
        """Process multiple aggregate specs."""
        if not visited_children:
            return []

        specs = []
        first_spec, rest_specs = visited_children[0][0], visited_children[0][1]
        specs.append(first_spec)

        additional_specs = []

        if rest_specs:
            additional_specs = [item[3] for item in rest_specs if item]

        return [first_spec] + additional_specs

    def visit_generalization_spec(self, node, visited_children):
        """Process a single aggregate specification."""
        _, _, agg_columns, _, replacement_section, _, _ = visited_children
        return {"columns": agg_columns, **replacement_section}

    def visit_generalization_columns(self, node, visited_children):
        """Process columns in aggregate action."""
        _, _, col_names = visited_children
        return col_names

    def visit_replacement_section(self, node, visited_children):
        """Process replacement section"""
        _, _, _, replacement_pairs, _, rest_of_values = visited_children
        replacements_dict = dict(replacement_pairs)
        if rest_of_values:
            rest_of_values = rest_of_values[0][1].strip()
        else:
            rest_of_values = None

        return {"replacements": replacements_dict, "rest_of_values": rest_of_values}

    def visit_replacement_pairs(self, node, visited_children):
        """Process replacement pairs."""
        # Extract first pair
        original, _, _, new, rest = visited_children

        # Process the first pair
        pairs = [(original, new)]

        # Process the rest pairs
        if rest:
            for item in rest:
                _, _, next_original, _, _, next_new = item
                pairs.append((next_original, next_new))

        return pairs

    def visit_original_value(self, node, visited_children):
        """Extract original value."""
        return node.text.strip()

    def visit_new_value(self, node, visited_children):
        """Extract new value."""
        return node.text.strip()

    def visit_rest_of_values(self, node, visited_children):
        """Process the rest of values."""
        _, _, new_value = visited_children
        return new_value

    def visit_stats(self, node, visited_children):
        """Process Define Stats section."""
        _, _, _, _, first_stat, rest_stats, _, _ = visited_children
        stats_entries = [first_stat]
        for stat_group in rest_stats:
            if stat_group and len(stat_group) >= 3:
                stats_entries.append(stat_group[2])
        return stats_entries

    def visit_stat(self, node, visited_children):
        """Process a single statistical entry."""
        _, _, columns, _, function, _, _ = visited_children
        return {"columns": columns, "function": function}

    def visit_columns_stat(self, node, visited_children):
        """Process statistical columns."""
        _, _, _, _, first_col_stat, rest_col_stat, _, _ = visited_children
        columns_dict = first_col_stat if isinstance(
            first_col_stat, dict) else {}

        # Process remaining column stats correctly
        for item in rest_col_stat:
            if isinstance(item, list) and len(item) > 2 and isinstance(item[2], dict):
                columns_dict.update(item[2])  # Merge into the dictionary

        return columns_dict

    def visit_col_stat(self, node, visited_children):
        """Process column statistics with support for both numeric and string values."""
        col_name = visited_children[0]
        value = visited_children[-1]

        # Handle cases where value is inside a list
        if isinstance(value, list):
            value = value[0] if len(value) > 0 else ""

        # Try converting value to int if it's numeric
        try:
            value = int(value)
        except ValueError:
            value = value.strip()

        return {col_name: value}

    def visit_function(self, node, visited_children):
        """Process statistical function type."""
        _, _, func_type = visited_children
        return func_type

    def visit_func_type(self, node, visited_children):
        """Extract function type."""
        return node.text.strip()

    def generic_visit(self, node, visited_children):
        """Fallback for unhandled nodes."""
        return visited_children or node.text
