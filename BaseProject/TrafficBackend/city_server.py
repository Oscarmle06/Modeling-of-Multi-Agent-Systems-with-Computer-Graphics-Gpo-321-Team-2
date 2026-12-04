# TC2008B. Sistemas Multiagentes y Gráficas Computacionales
# Python flask server to interact with webGL.
# Octavio Navarro. 2024

import os
import re
import threading
import webbrowser
import requests
from flask import Flask, request, jsonify
from flask_cors import CORS, cross_origin
from traffic_base.agent import *
from traffic_base.model import CityModel

# Size of the board:
number_agents = 10
width = 28
height = 28
mapName = "2026_base.txt"
cityModel = None
currentStep = 0

# Contest API. Change year, classroom and team name here (or with the env vars).
contestUrl = os.environ.get("CONTEST_API_URL", "http://localhost:5000/api/")
contestYear = int(os.environ.get("CONTEST_YEAR", "2026"))
contestClassroom = int(os.environ.get("CONTEST_CLASSROOM", "301"))
contestTeam = os.environ.get("CONTEST_TEAM", "Equipo 2")

# Page opened in the browser when the server starts
frontendUrl = os.environ.get("FRONTEND_URL", "http://localhost:5173/?map=2026")

# This application will be used to interact with WebGL
app = Flask("Traffic example")
cors = CORS(app, origins=["http://localhost"])


# This route will be used to send the parameters of the simulation to the server.
# The servers expects a POST request with the parameters in a.json.
@app.route("/init", methods=["GET", "POST"])
@cross_origin()
def initModel():
    global currentStep, cityModel, number_agents, width, height, mapName

    if request.method == "POST":
        try:
            number_agents = int(request.json.get("NAgents"))
            width = int(request.json.get("width"))
            height = int(request.json.get("height"))
            # Name of the map file, like 2021_base.txt
            mapName = request.json.get("map", mapName)
            if not re.fullmatch(r"\d{4}_base\.txt", mapName):
                raise ValueError(f"Invalid map: {mapName}")
            currentStep = 0

        except Exception as e:
            print(e)
            return jsonify({"message": "Error initializing the model"}), 500

    print(f"Model parameters:{number_agents, width, height}")

    # Create the model using the parameters sent by the application
    cityModel = CityModel(number_agents, map_name=mapName, look_ahead=True, adaptive_lights=True)

    # Return a message to saying that the model was created successfully
    return jsonify(
        {"message": f"Parameters recieved, model initiated.\nSize: {width}x{height}"}
    )


# This route changes the settings of the running model without restarting it.
# Expects a POST with JSON, any of: {"spawnEvery": 1..100, "beesPerSpawn": 1..10, "replanAfter": 1..10}
# The sliders in the frontend already keep the values in range.
@app.route("/settings", methods=["POST"])
@cross_origin()
def updateSettings():
    global cityModel
    spawnEvery = request.json.get("spawnEvery")
    if spawnEvery is not None:
        cityModel.spawn_every = spawnEvery

    beesPerSpawn = request.json.get("beesPerSpawn")
    if beesPerSpawn is not None:
        cityModel.bees_per_spawn = beesPerSpawn

    replanAfter = request.json.get("replanAfter")
    if replanAfter is not None:
        cityModel.replan_after = replanAfter

    return jsonify({"message": "Settings updated."})


# This route will be used to get the positions of the agents
@app.route("/getAgents", methods=["GET"])
@cross_origin()
def getAgents():
    global cityModel

    if request.method == "GET":
        # Get the positions of the agents and return them to WebGL in JSON.json.t.
        # Note that the positions are sent as a list of dictionaries, where each dictionary has the id and position of an agent.
        # The y coordinate is set to 1, since the agents are in a 3D world. The z coordinate corresponds to the row (y coordinate) of the grid in mesa.
        try:
            agentCells = cityModel.grid.all_cells.select(
                lambda cell: any(isinstance(obj, Bee) for obj in cell.agents)
            ).cells
            # print(f"CELLS: {agentCells}")

            agents = [
                (cell.coordinate, agent)
                for cell in agentCells
                for agent in cell.agents
                if isinstance(agent, Bee)
            ]
            # print(f"AGENTS: {agents}")

            agentPositions = [
                {"id": str(a.unique_id), "x": coordinate[0], "y": 1, "z": cityModel.height - 1 - coordinate[1]}
                for (coordinate, a) in agents
            ]
            # print(f"AGENT POSITIONS: {agentPositions}")

            return jsonify({"positions": agentPositions})
        except Exception as e:
            print(e)
            return jsonify({"message": "Error with the agent positions"}), 500


# This route will be used to get the positions of the obstacles
@app.route("/getObstacles", methods=["GET"])
@cross_origin()
def getObstacles():
    global cityModel

    if request.method == "GET":
        try:
            # Get the positions of the obstacles and return them to WebGL in JSON.json.t.
            # Same as before, the positions are sent as a list of dictionaries, where each dictionary has the id and position of an obstacle.

            obstacleCells = cityModel.grid.all_cells.select(
                lambda cell: any(isinstance(obj, Obstacle) for obj in cell.agents)
            )
            # print(f"CELLS: {agentCells}")

            agents = [
                (cell.coordinate, agent)
                for cell in obstacleCells
                for agent in cell.agents
                if isinstance(agent, Obstacle)
            ]
            # print(f"AGENTS: {agents}")

            obstaclePositions = [
                {"id": str(a.unique_id), "x": coordinate[0], "y": 1, "z": coordinate[1]}
                for (coordinate, a) in agents
            ]
            # print(f"OBSTACLE POSITIONS: {obstaclePositions}")

            return jsonify({"positions": obstaclePositions})
        except Exception as e:
            print(e)
            return jsonify({"message": "Error with obstacle positions"}), 500


# This route will be used to get the whole map (static, requested once)
@app.route("/getMap", methods=["GET"])
@cross_origin()
def getMap():
    global cityModel

    if request.method == "GET":
        try:
            cells = []
            for cell in cityModel.grid.all_cells:
                for a in cell.agents:
                    # The map only has the fixed elements, not the bees
                    if isinstance(a, Bee):
                        continue
                    # z is the row of the map file, so the map looks like the file
                    item = {
                        "x": cell.coordinate[0],
                        "z": cityModel.height - 1 - cell.coordinate[1],
                        "type": type(a).__name__,
                    }
                    if isinstance(a, Road):
                        item["direction"] = a.direction
                    elif isinstance(a, Flower):
                        item["id"] = str(a.unique_id)
                        item["color"] = a.color
                    cells.append(item)

            return jsonify(
                {"width": cityModel.width, "height": cityModel.height, "cells": cells}
            )
        except Exception as e:
            print(e)
            return jsonify({"message": "Error with the map"}), 500


# This route will be used to get the color of the traffic lights
@app.route("/getLights", methods=["GET"])
@cross_origin()
def getLights():
    global cityModel

    if request.method == "GET":
        try:
            lights = [
                {"id": str(a.unique_id), "color": a.color}
                for a in cityModel.agents
                if isinstance(a, Flower)
            ]
            return jsonify({"lights": lights})
        except Exception as e:
            print(e)
            return jsonify({"message": "Error with the traffic lights"}), 500


# This route will be used to update the model
@app.route("/update", methods=["GET"])
@cross_origin()
def updateModel():
    global currentStep, cityModel
    if request.method == "GET":
        try:
            # Update the model and return a message to WebGL saying that the model was updated successfully
            # The simulation stops when no more bees can be added (see CityModel.step)
            if cityModel.running:
                cityModel.step()
                currentStep += 1
            return jsonify(
                {
                    "message": f"Model updated to step {currentStep}.",
                    "currentStep": currentStep,
                    "finished": not cityModel.running,
                }
            )
        except Exception as e:
            print(e)
            return jsonify({"message": "Error during step."}), 500


# This route sends the current state of the simulation to the contest API
# and returns its answer.
@app.route("/validate_attempt", methods=["GET"])
@cross_origin()
def validateAttempt():
    global cityModel
    if cityModel is None:
        return jsonify({"message": "No simulation running. Open the frontend first."}), 409
    data = {
        "year": contestYear,
        "classroom": contestClassroom,
        "name": contestTeam,
        "current_cars": sum(1 for a in cityModel.agents if isinstance(a, Bee)),
        "total_arrived": cityModel.total_arrived,
        "total_spawned": cityModel.total_spawned,
    }
    try:
        response = requests.post(contestUrl + "validate_attempt", json=data, timeout=10)
        return jsonify({"sent": data, "status": response.status_code, "response": response.json()})
    except Exception as e:
        # The data is still shown when the contest API does not answer
        print(e)
        return jsonify({"sent": data, "message": "Error validating the attempt", "error": str(e)}), 502


if __name__ == "__main__":
    # Run the flask server in port 8585
    host = os.environ.get("FLASK_HOST", "localhost")
    port = int(os.environ.get("FLASK_PORT", "8585"))
    debug = os.environ.get("FLASK_DEBUG", "true").lower() in ("1", "true", "yes")
    # Open the frontend once. With the debug reloader only the child process serves,
    # so it is the one that opens the page. Not in Docker (no browser there).
    reloaderChild = os.environ.get("WERKZEUG_RUN_MAIN") == "true"
    if os.environ.get("OPEN_BROWSER", "true").lower() in ("1", "true", "yes") and (reloaderChild or not debug):
        threading.Timer(1.5, webbrowser.open, args=[frontendUrl]).start()
    app.run(host=host, port=port, debug=debug)
