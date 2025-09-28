from fastapi import APIRouter, status, HTTPException, Query
from .data_model import Project, ProjectFilterParams, PolicyModel, MappingModel
from fastapi.encoders import jsonable_encoder
import json
from fastapi.responses import FileResponse
from .utiles import (
    create_project_record,
    # published_project_on_hedera,
    get_project_by_id,
    # get_all_projects,
    # generate_graph_in_html,
    # getGraph
)
from copy import deepcopy
import uuid
from utiles import convert_csv_text_to_dataframe
from policy import Policy
from csv_mapping import Mapping
from typing import Annotated
import os

router = APIRouter(prefix="/project", tags=["project"])


@router.post("/", status_code=status.HTTP_201_CREATED)
async def create_project(project: Project):
    project_id = str(uuid.uuid4())
    csv_data = convert_csv_text_to_dataframe(project.csv_file_content)

    mapping = Mapping(csv_data=csv_data,
                      mapping_data=project.mapping_file_content)

    policy = Policy(
        policies=project.policy_file_content,
        mapping=mapping,
    )

    raw_graph = mapping.generate_raw_graph()
    # raw_graph_in_html = generate_graph_in_html(raw_graph)
    # raw_graph.serialize(
    #     destination=f"./rdf_files/{project_id}_raw_graph.ttl",
    #     format="turtle",
    #     encoding="utf-8",
    # )

    policy_graph = None
    # policy_graph_in_html = ""

    if policy.policies != "":

        tree = policy.parsePolicy()
        if "error" in tree:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=tree["error"],
            )

        walk_tree = policy.visit(tree)
        walk_tree_in_json = policy.transform_walk_tree_to_json(walk_tree)

        verify_columns = policy.verify_columns(walk_tree_in_json)
        if verify_columns is not None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=verify_columns["error"],
            )

        policy_verify_action_type = policy.verify_action_type(
            walk_tree_in_json)
        if policy_verify_action_type is not None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=policy_verify_action_type["error"],
            )

        policy_graph = policy.perform_action_on_data(
            walk_tree_in_json, deepcopy(raw_graph)
        )
        # policy_graph_in_html = generate_graph_in_html(policy_graph)
        # policy_graph.serialize(
        #     destination=f"./rdf_files/{project_id}_policy_graph.ttl",
        #     encoding="utf-8",
        #     format="turtle",
        # )

    project_id = create_project_record(
        project,
        project_id,
        raw_graph,
        # raw_graph_in_html,
        policy_graph,
        # policy_graph_in_html,
    )

    if project_id is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred while creating the project record.",
        )

    return {"project_id": project_id}


# @router.put("/publish/", status_code=status.HTTP_200_OK)
# async def publish_project_hedera(filter_query: Annotated[ProjectFilterParams, Query()]):
#     project_id = filter_query.project_id
#     user_id = filter_query.user_id
#     project_id = published_project_on_hedera(project_id, user_id)
#     if project_id is None:
#         raise HTTPException(
#             status_code=status.HTTP_204_NO_CONTENT,
#             detail="The project is not found in the database.",
#         )
#     return {"message": "Project published successfully."}


@router.get("/extract/", status_code=status.HTTP_200_OK)
async def extract_project_hedera(
    filter_query: Annotated[ProjectFilterParams, Query()],
):
    project_id = filter_query.project_id
    project = get_project_by_id(project_id)
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="The project is not found in the database.",
        )
    # json_project = jsonable_encoder(project)

    # with open(f"./api_datas/{project_id}_project.json", "w") as project_file:
    #     json.dump(json_project, project_file)

    return project


@router.post("/policy", status_code=status.HTTP_200_OK)
async def create_policy(policy: PolicyModel):
    policy_content = policy.rules_specification
    csv_data = convert_csv_text_to_dataframe(policy.csv_file_content)
    mapping = Mapping(mapping_data={}, csv_data=csv_data)
    policy_object = Policy(policies=policy_content, mapping=mapping)
    tree = policy_object.parsePolicy()
    tree_visited = ""
    if "error" in tree:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=tree["error"],
        )
    try:
        tree_visited = policy_object.visit(tree)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Error in the policy contents: {str(e)}",
        )
    walk_tree_in_json = policy_object.transform_walk_tree_to_json(tree_visited)
    policy_verify = policy_object.verify_columns(walk_tree_in_json)
    if policy_verify is not None:
        return policy_verify
    policy_verify_action_type = policy_object.verify_action_type(
        walk_tree_in_json)
    if policy_verify_action_type is not None:
        return policy_verify_action_type
    # policy_data = {
    #     "rules_specification": policy_content,
    # }

    # with open(f"./api_datas/policy.json", "w") as policy_file:
    #     json.dump(policy_data, policy_file, indent=4)

    return {"message": "Policy validated successfully!", "policy_content": policy_content}


@router.post("/mapping", status_code=status.HTTP_200_OK)
async def create_mapping(mapping: MappingModel):
    csv_data = convert_csv_text_to_dataframe(mapping.csv_file_content)
    mapping_object = Mapping(mapping_data={}, csv_data=csv_data)
    # we get the key dimension and we strip the spaces
    key_dimensions = mapping.key_dimensions.split(",")
    key_dimensions = [dimension.strip() for dimension in key_dimensions]
    if not set(key_dimensions).issubset(set(csv_data.columns)):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Key dimensions are not in the CSV file.",
        )
    mapping = mapping_object.generate_mapping(
        df=csv_data,
        cube_name=mapping.cube_name,
        description_en=mapping.description_en,
        publisher_iri=mapping.publisher_iri,
        creator_iri=mapping.creator_iri,
        contributor_iri=mapping.contributor_iri,
        contributor_name=mapping.contributor_name,
        contact_email=mapping.contact_email,
        contact_name=mapping.contact_name,
        base_uri=mapping.base_uri,
        identifier=mapping.identifier,
        namespace=mapping.namespace,
        key_dimensions=key_dimensions,
        output_file_name=mapping.output_file_name,
    )

    return mapping


# @router.get("/graphs/{file_name}", status_code=status.HTTP_200_OK)
# async def get_graph_content(file_name: str):
#     temp_file_path = f"./tmp_html/{file_name}"
#     try:
#         file_response = FileResponse(path=temp_file_path)
#     except Exception as e:
#         raise HTTPException(
#             status_code=status.HTTP_404_NOT_FOUND,
#             detail="The file is not found in the server.",
#         )
#     os.remove(temp_file_path)
#     return file_response
# @router.get("/specific_project/", status_code=status.HTTP_200_OK)
# async def get_specific_project(
#     filter_query: Annotated[ProjectFilterParams, Query()],
# ):
#     project_id = filter_query.project_id
#     user_id = filter_query.user_id
#     project = get_project_by_id(project_id, user_id)
#     if project is None:
#         raise HTTPException(
#             status_code=status.HTTP_404_NOT_FOUND,
#             detail="The project is not found in the database.",
#         )
#     graphs_urls = getGraph(project_id, user_id)
#     return {
#         "project_name": project["project_name"],
#         "project_description": project["project_description"],
#         "raw_graph_url": graphs_urls["raw_graph_url"],
#         "policy_graph_url": graphs_urls["policy_graph_url"],
#     }
# @router.get("/projects/", status_code=status.HTTP_200_OK)
# async def get_projects(user_id: str):
#     projects = get_all_projects(user_id)
#     return {"projects": projects}
