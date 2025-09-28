from pymongo import MongoClient
from dotenv import load_dotenv, find_dotenv
from .data_model import Project
from rdflib import Graph, Literal
from urllib.parse import quote_plus
from utiles import ProjectStatus
from pyvis.network import Network
from rdflib.namespace import split_uri
import os
import tempfile


load_dotenv(find_dotenv())

mongo_user_name = quote_plus(os.getenv("MONGO_INITDB_ROOT_USERNAME"))
mongo_password = quote_plus(os.getenv("MONGO_INITDB_ROOT_PASSWORD"))

MONGO_URI = f"mongodb://{mongo_user_name}:{mongo_password}@localhost:27017/?authSource=linked_data_governance"


client = MongoClient(MONGO_URI)
database_name = "linked_data_governance"
db = client[database_name]


def database_exist() -> bool:
    """
    Check if the specified database exists in the MongoDB client.
    Returns:
        bool: True if the database exists, False otherwise.
    """
    if database_name in client.list_database_names():
        return True

    return False


def create_database():
    """
    Creates a database if it does not already exist.

    This function checks if a database exists. If it does, it prints a message
    indicating that the database already exists. If it does not, it creates the
    database and prints a message indicating that the database is being created.

    Returns:
        None
    """
    if database_exist():
        print(f"{database_name} database already exists.")
    else:
        print(f"Creating {database_name} database.")
        client[database_name]


def create_project_record(
    project: Project,
    project_id: str,
    raw_graph: Graph,
    # raw_graph_in_html: str,
    policy_graph: Graph = None,
    # policy_graph_in_html: str = None
):
    """
    Creates a project record in the database.
    Args:
        project (Project): The project object containing project details.
        project_id (str): The unique identifier for the project.
        raw_graph (Graph): The raw RDF graph of the project.
        raw_graph_in_html (str): The HTML representation of the raw graph.
        policy_graph (Graph, optional): The policy RDF graph of the project. Defaults to None.
        policy_graph_in_html (str, optional): The HTML representation of the policy graph. Defaults to None.
    Returns:
        str: The unique identifier of the inserted project record.
    """
    raw_graph_string = raw_graph.serialize(format="turtle", encoding="utf-8").decode(
        "utf-8"
    )

    policy_graph_string = None
    if policy_graph is not None:
        policy_graph_string = policy_graph.serialize(
            format="turtle", encoding="utf-8"
        ).decode("utf-8")

    projects = db["projects"]
    project_data = {
        "_id": project_id,
        "project_name": project.project_name,
        "project_description": project.project_description,
        "status": ProjectStatus.Draft.name,
        "csv_file_content": project.csv_file_content,
        "mapping_file_content": project.mapping_file_content,
        "policy_file_content": project.policy_file_content,
        "raw_graph": raw_graph_string,
        "policy_graph": policy_graph_string,
        # "raw_graph_in_html": raw_graph_in_html,
        # "policy_graph_in_html": policy_graph_in_html,
    }
    project_id = projects.insert_one(project_data).inserted_id
    return str(project_id)


def published_project_on_hedera(project_id: str, user_id: str):
    """
    Updates the status of a project to 'Published' in the database for a given project ID and user ID.
    Args:
        project_id (str): The unique identifier of the project to be updated.
        user_id (str): The unique identifier of the user who owns the project.
    Returns:
        str or None: The project ID if the update was successful, otherwise None.
    """
    r = db.projects.update_one(
        {"_id": project_id, "user_id": user_id},
        {"$set": {"status": ProjectStatus.Published.name}},
    )
    if r.modified_count == 0:
        # The project was not updated
        return None
    return project_id


def get_project_by_id(project_id: str):
    """
    Retrieve a project record from the database by project ID and user ID.
    Args:
        project_id (str): The unique identifier of the project to retrieve.
    Returns:
        dict or None: The project record if found, otherwise None.
    """
    project = db.projects.find_one({"_id": project_id})
    return project


def get_all_projects(user_id: str):
    """
    Retrieve all project records from the database for a given user ID.
    Args:
        user_id (str): The unique identifier of the user.
    Returns:
        list: A list of project records.
    """
    projects = db.projects.find({"user_id": user_id})
    return projects


def generate_graph_in_html(graph: Graph):
    """
    Generate a network graph in HTML format.
    Args:
        graph (Graph): The RDF graph to be visualized.
    Returns:
        str: The HTML content of the network graph.
    """
    net = Network(height="800px", width="100%", directed=True)
    net.toggle_physics(False)
    net.set_options(
        """
        var options = {
        "physics": {
            "enabled": false
        }
    }
    """
    )
    for s, p, o in graph:
        s_last_part = str(s).split("/")[-1]
        o_last_part = str(o).split("/")[-1]
        p_last_part = split_uri(p)[1]

        if isinstance(o, Literal):
            net.add_node(o_last_part, label=o_last_part, shape="box")
        else:
            net.add_node(o_last_part, label=o_last_part, shape="ellipse")

        net.add_node(s_last_part, label=s_last_part)
        net.add_node(p_last_part, label=p_last_part)
        net.add_edge(s_last_part, o_last_part, label=p_last_part)

    html = net.generate_html()
    return html


def getGraph(project_id: str, user_id: str):
    project = db.projects.find_one({"_id": project_id, "user_id": user_id})
    if project is None:
        return None

    raw_graph_in_html = project["raw_graph_in_html"]
    policy_graph_in_html = project["policy_graph_in_html"]
    tmp_files_path = "./tmp_html"
    if not os.path.exists(tmp_files_path):
        os.makedirs(tmp_files_path)

    with tempfile.NamedTemporaryFile(
        dir=tmp_files_path, delete=False, mode="w", suffix=".html"
    ) as f:
        f.write(raw_graph_in_html)
        raw_graph_path = f.name

    with tempfile.NamedTemporaryFile(
        dir=tmp_files_path, delete=False, mode="w", suffix=".html"
    ) as f:
        f.write(policy_graph_in_html)
        policy_graph_path = f.name  # the full file path of the file

    raw_graph_filename = os.path.basename(raw_graph_path)
    policy_graph_filename = os.path.basename(policy_graph_path)

    return {
        "raw_graph_url": f"http://localhost:8000/project/graphs/{raw_graph_filename}",
        "policy_graph_url": f"http://localhost:8000/project/graphs/{policy_graph_filename}",
    }
