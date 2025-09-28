from datetime import datetime
from dotenv import load_dotenv, find_dotenv
import os
import json
from dataclasses import dataclass
import pandas as pd
from rdflib import Graph
from pylindas.pycube import Cube
import copy


@dataclass
class Mapping:
    """
    A class used to handle the mapping and processing of CSV data to generate RDF graphs.
    """

    mapping_data: dict
    """The mapping data needed to transform the csv datas into rdf datas."""
    csv_data: pd.DataFrame
    """The csv datas."""

    def generate_raw_graph(
        self,
    ) -> Graph:
        """
        Generates a raw graph from the provided CSV data and mapping, and saves it to the specified directory.
        Args:
            csv_data : pd.DataFrame
                The input CSV data as a pandas DataFrame.
            mapping_data : dict
                The mapping configuration for the cube.

        Returns:
            Graph: The generated RDF graph.
        """
        cube_mapping_data = copy.deepcopy(
            self.mapping_data
        )  # since Cube modifies the mapping data, we need to make a copy
        cube = Cube(
            dataframe=self.csv_data,
            cube_yaml=cube_mapping_data,
            environment="TEST",
            local=True,
        )
        print(cube)
        cube.prepare_data()
        print(cube)
        cube.write_cube()
        cube.write_observations()
        print(cube)
        cube_graph = cube._graph

        return cube_graph

    def generate_mapping(
        self,
        df: pd.DataFrame,
        cube_name: str,
        description_en: str,
        publisher_iri: str,
        creator_iri: str,
        contributor_iri: str,
        contributor_name: str,
        contact_email: str,
        contact_name: str,
        base_uri: str,
        identifier: str,
        namespace: str,
        key_dimensions: list,
        output_file_name: str,
        periodicite: str = "yearly",
        version: str = "1.0",
        statut: str = "Draft",
        visualize: bool = True
    ) -> dict:
        """
        Generates a mapping JSON file for a given dataset and metadata.

        Parameters:
        -----------
        df : pd.DataFrame
            The input DataFrame containing the dataset to be mapped.
        cube_name : str
            The name of the data cube.
        description_en : str
            The English description of the data cube.
        publisher_iri : str
            The IRI of the publisher.
        creator_iri : str
            The IRI of the creator.
        contributor_iri : str
            The IRI of the contributor.
        contributor_name : str
            The name of the contributor.
        contact_email : str
            The contact email address for the data cube.
        contact_name : str
            The contact name for the data cube.
        base_uri : str
            The base URI for the data cube.
        identifier : str
            The unique identifier for the data cube.
        version : str
            The version of the data cube. Default is "1.0".
        statut : str
            The status of the data cube (e.g., "published", "draft"). Default is "Draft".
        visualize : bool
            Whether the data cube should be visualized. Default is True.
        periodicite : str
            The periodicity of the data cube (e.g., "annual", "monthly"). Default is "yearly".
        namespace : str
            The namespace for the data cube.
        key_dimensions : list
            A list of column names in the DataFrame that are key dimensions.
        output_file_name : str
            The name of the output JSON file.

        Returns:
        --------
        dict
            A dictionary representing the mapping of the data cube.

        Notes:
        ------
        - The mapping is saved as a JSON file in the current working directory.
        - The dimensions of the data cube are automatically inferred from the DataFrame columns.
        - The function handles different data types (e.g., numeric, datetime, object) for dimensions.

        Example:
        --------
        >>> mapping = generate_mapping(
        ...     df=admissions,
        ...     cube_name="Hospital Admissions",
        ...     description_en="A dataset of hospital admissions.",
        ...     publisher_iri="http://example.org/publisher",
        ...     creator_iri="http://example.org/creator",
        ...     contributor_iri="http://example.org/contributor",
        ...     contributor_name="John Doe",
        ...     contact_email="contact@example.org",
        ...     contact_name="Jane Doe",
        ...     base_uri="http://example.org/base",
        ...     identifier="hospital_admissions",
        ...     version="1.0",
        ...     statut="Draft",
        ...     visualize=True,
        ...     periodicite="yearly",
        ...     namespace="namespace",
        ...     key_dimensions=["admission_type", "insurance"],
        ...     output_file_name="mapping_output"
        ... )
        """

        cube_name_translations = {
            "en": cube_name,
            "de": cube_name,
            "fr": cube_name,
            "it": cube_name
        }

        description_translations = {
            "en": description_en,
            "de": description_en,
            "fr": description_en,
            "it": description_en
        }

        mapping = {
            "Name": cube_name_translations,
            "Description": description_translations,
            "Publisher": [{"IRI": publisher_iri}],
            "Creator": [{"IRI": creator_iri}],
            "Contributor": [{"IRI": contributor_iri, "NAME": contributor_name}],
            "Date Created": datetime.now().strftime("%Y-%m-%dT%H:%M:%S.000Z"),
            "Contact Point": {"E-Mail": contact_email, "NAME": contact_name},
            "Base-URI": base_uri,
            "Identifier": identifier,
            "Version": version,
            "Work Status": statut,
            "Visualize": visualize,
            "Accrual Periodicity": periodicite,
            "Namespace": namespace,
            "dimensions": {},
        }

        for dimension in df.columns:
            dimension_name = dimension.capitalize()
            dimension_name_translations = {
                "en": dimension_name,
                "de": dimension_name,
                "fr": dimension_name,
                "it": dimension_name
            }

            description_translations = {
                "de": f"Description de {dimension_name}",
                "en": f"Description of {dimension_name}",
                "fr": f"Description de {dimension_name}",
                "it": f"Descrizione di {dimension_name}",
            }

            dim = {
                "name": dimension_name_translations,
                "description": description_translations,
                "dimension-type": "Key Dimension" if dimension in key_dimensions else "Annotation",
                "scale-type": "nominal" if df[dimension].dtype == "object" else "ordinal",
                "path": dimension,
            }

            if pd.api.types.is_numeric_dtype(df[dimension]):
                dim["data-kind"] = {"type": "quantitative"}

            if pd.api.types.is_datetime64_any_dtype(df[dimension]):
                dim["data-kind"] = {"type": "temporal", "unit": "year"}

            if df[dimension].dtype == "object":
                dim["mapping"] = {"value-type": "Literal"}

            mapping["dimensions"][dimension] = dim

        # Save the mapping to a JSON file
        # with open(f"./{output_file_name}.json", "w") as f:
        #     json.dump(mapping, f, indent=4)

        return mapping
