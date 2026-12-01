/*
 * Functions to connect to an external API to get the coordinates of agents
 *
 * Gilberto Echeverria
 * 2026-09-04
 */


'use strict';

import { randomColor, type Color } from '../libs/color.ts';
import { Object3DProgram } from './object3d_multi_shader';
import { Scene } from '../libs/scene_multi_shader.js';

// Define the agent server URI
const agent_server_uri = "http://localhost:8585/";

// Initialize arrays to store agents and obstacles
export const agents: Object3DProgram[] = [];
export const obstacles: Object3DProgram[] = [];
// Cells of the map (roads, buildings, traffic lights, destinations)
export const mapCells: Object3DProgram[] = [];
// Size of the map, set by getMap
export const mapSize = { width: 0, height: 0 };

// Color and size (x, y, z) of each type of cell
const cellStyle: Record<string, { color: Color, scale: [number, number, number] }> = {
    Road: { color: [0.2, 0.2, 0.2, 1], scale: [1, 0.1, 1] },
    Obstacle: { color: [0.55, 0.55, 0.6, 1], scale: [0.9, 1.5, 0.9] },
    Destination: { color: [0.2, 0.8, 0.3, 1], scale: [0.9, 0.2, 0.9] },
    Traffic_Light: { color: [1, 0.9, 0.1, 1], scale: [0.5, 1, 0.5] },
};

// Color of the roads, one for each direction
const roadColors: Record<string, Color> = {
    Right: [0.2, 0.55, 0.9, 1],
    Left: [0.95, 0.6, 0.15, 1],
    Up: [0.6, 0.4, 0.85, 1],
    Down: [0.2, 0.75, 0.65, 1],
};

// Define the data object to send to the server
const initData = {
    NAgents: 20,
    width: 28,
    height: 28
};


/* FUNCTIONS FOR THE INTERACTION WITH THE MESA SERVER */

/*
 * Initializes the agents model by sending a POST request to the agent server.
 */
export async function initAgentsModel() {
    try {
        // Send a POST request to the agent server to initialize the model
        let response = await fetch(agent_server_uri + "init", {
            method: 'POST',
            headers: { 'Content-Type':'application/json' },
            body: JSON.stringify(initData)
        });

        // Check if the response was successful
        if (response.ok) {
            // Parse the response as JSON and log the message
            let result = await response.json();
            console.log(result.message);
        }

    } catch (error) {
        // Log any errors that occur during the request
        console.log(error);
    }
}

/*
 * Retrieves the current positions of all agents from the agent server.
 */
export async function getAgents(
    scene: Scene,
    name: string,
) {
    try {
        // Send a GET request to the agent server to retrieve the agent positions
        let response = await fetch(agent_server_uri + "getAgents");

        // Check if the response was successful
        if (response.ok) {
            // Parse the response as JSON
            let result = await response.json();

            // Log the agent positions
            //console.log("getAgents positions: ", result.positions)

            // Check if the agents array is empty
            if (agents.length == 0) {
                // Create new agents and add them to the agents array
                for (const agent of result.positions) {
                    const newAgent = scene.duplicateObject(name + agent.id, name, randomColor());
                    newAgent.id = agent.id;
                    newAgent.setPosition(agent.x, agent.y, agent.z);
                    // Store the initial position
                    newAgent['oldPosArray'] = newAgent.posArray;
                    agents.push(newAgent);
                }
                // Log the agents array
                //console.log("Agents:", agents);

            } else {
                // Update the positions of existing agents
                for (const agent of result.positions) {
                    const current_agent = agents.find((object3d) => object3d.id == agent.id);

                    // Check if the agent exists in the agents array
                    if(current_agent != undefined){
                        // Update the agent's position
                        current_agent.oldPosArray = current_agent.posArray;
                        current_agent.setPosition(agent.x, agent.y, agent.z);
                    }

                    //console.log("OLD: ", current_agent.oldPosArray,
                    //            " NEW: ", current_agent.posArray);
                }
            }
        }

    } catch (error) {
        // Log any errors that occur during the request
        console.log(error);
    }
}

/*
 * Retrieves the current positions of all obstacles from the agent server.
 */
export async function getObstacles(
    scene: Scene,
    name: string,
) {
    try {
        // Send a GET request to the agent server to retrieve the obstacle positions
        let response = await fetch(agent_server_uri + "getObstacles");

        // Check if the response was successful
        if (response.ok) {
            // Parse the response as JSON
            let result = await response.json();

            // Create new obstacles and add them to the obstacles array
            for (const obstacle of result.positions) {
                const newObstacle = scene.duplicateObject(name + obstacle.id, name, randomColor());
                newObstacle.id = obstacle.id;
                newObstacle.setPosition(obstacle.x, obstacle.y, obstacle.z);
                obstacles.push(newObstacle);
            }
            // Log the obstacles array
            //console.log("Obstacles:", obstacles);
        }

    } catch (error) {
        // Log any errors that occur during the request
        console.log(error);
    }
}

/*
 * Retrieves the map from the server and creates one object per cell.
 */
export async function getMap(
    scene: Scene,
    name: string,
) {
    try {
        let response = await fetch(agent_server_uri + "getMap");

        if (response.ok) {
            let result = await response.json();
            mapSize.width = result.width;
            mapSize.height = result.height;

            for (const cell of result.cells) {
                const style = cellStyle[cell.type];
                const color = cell.type == "Road"
                    ? roadColors[cell.direction] : style.color;

                const newCell = scene.duplicateObject(
                    name + "map" + mapCells.length, name, color);
                newCell.transforms.s.x = style.scale[0];
                newCell.transforms.s.y = style.scale[1];
                newCell.transforms.s.z = style.scale[2];
                newCell.setPosition(cell.x, style.scale[1] / 2, cell.z);
                mapCells.push(newCell);
            }
        }

    } catch (error) {
        console.log(error);
    }
}

/*
 * Updates the agent positions by sending a request to the agent server.
 */
export async function update(
    scene: Scene,
    name: string,
) {
    try {
        // Send a request to the agent server to update the agent positions
        let response = await fetch(agent_server_uri + "update");

        // Check if the response was successful
        if (response.ok) {
            // Retrieve the updated agent positions
            await getAgents(scene, name);
            // Log a message indicating that the agents have been updated
            //console.log("Updated agents");
        }

    } catch (error) {
        // Log any errors that occur during the request
        console.log(error);
    }
}
