from pydantic import BaseModel, Field
from typing import Dict, Any, List


class Project(BaseModel):
    project_name: str = Field(title="Project Name",
                              description="Name of the project")
    project_description: str = Field(
        title="Project Description", description="Description of the project"
    )
    csv_file_content: str = Field(
        title="CSV File Content",
        description="Content of the CSV file that will be transformed in RDF",
    )
    mapping_file_content: Dict[str, Any] = Field(
        title="Mapping File Content",
        description="Content of the mapping file that will be used to transform the CSV file in RDF",
    )
    policy_file_content: str = Field(
        title="Policy File Content",
        description="Content of the policy constraints file that will be used to protect the RDF data",
    )


class ProjectFilterParams(BaseModel):
    model_config = {"extra": "forbid"}
    project_id: str = Field(
        title="Project ID",
        description="The unique identifier of the project",
    )


class PolicyModel(BaseModel):
    rules_specification: str = Field(
        title="Policy",
        description="The policy constraints that will be used to protect the RDF data",
    )
    csv_file_content: str = Field(
        title="CSV File Content",
        description="Content of the CSV file that will be transformed in RDF",
    )


class MappingModel(BaseModel):
    csv_file_content: str = Field(
        title="CSV File Content",
        description="Content of the CSV file that will be transformed in RDF",
    )
    cube_name: str = Field(
        title="Cube Name",
        description="The name of the cube",
    )
    description_en: str = Field(
        title="Description",
        description="The description of the cube",
    )
    publisher_iri: str = Field(
        title="Publisher IRI",
        description="The IRI of the publisher",
    )
    creator_iri: str = Field(
        title="Creator IRI",
        description="The IRI of the creator",
    )
    contributor_iri: str = Field(
        title="Contributor IRI",
        description="The IRI of the contributor",
    ),
    base_uri: str = Field(
        title="Base URI",
        description="The base URI of the cube",
    ),
    identifier: str = Field(
        title="Identifier",
        description="The identifier of the cube",
    )
    contributor_name: str = Field(
        title="Contributor Name",
        description="The name of the contributor",
    ),
    contact_name: str = Field(
        title="Contact Name",
        description="The name of the contact person",
    )
    contact_email: str = Field(
        title="Contact Email",
        description="The email of the contact person",
    )
    namespace: str = Field(
        title="Namespace",
        description="The namespace of the cube",
    )
    key_dimensions: str = Field(
        title="Key Dimensions",
        description="The key dimensions of the cube separated by commas",
    )
    output_file_name: str = Field(
        title="Output File Name",
        description="The name of the output file",
    )
