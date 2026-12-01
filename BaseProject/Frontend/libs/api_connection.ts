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
import { type Model } from './obj_model';

// Define the agent server URI
const agent_server_uri = "http://localhost:8585/";

// Initialize arrays to store agents and obstacles
export const agents: Object3DProgram[] = [];
export const obstacles: Object3DProgram[] = [];
// Cells of the map (roads, buildings, traffic lights, destinations)
export const mapCells: Object3DProgram[] = [];
// Size of the map, set by getMap
export const mapSize = { width: 0, height: 0 };
// 3D models, loaded in the main program: bee, beehive, flower, emerald,
// honey, block (the road) and tree
export const models: Record<string, Model> = {};
// Current step of the simulation, shown in the panel
export const status = { step: 0 };
// The traffic lights of the map, to change their color
const lights = new Map<string, Object3DProgram>();

// The 3D model drawn on top of some cells, and its size.
// The traffic lights start with the flower, see setLightColor.
const cellModels: Record<string, { model: string, size: number }> = {
    Flower: { model: 'flower', size: 1 },
    Beehive: { model: 'beehive', size: 0.9 },
    Obstacle: { model: 'tree', size: 1.4 },
};

// Color and size (x, y, z) of the flat tile under each type of cell
const cellStyle: Record<string, { color: Color, scale: [number, number, number] }> = {
    Obstacle: { color: [0.3, 0.55, 0.25, 1], scale: [1, 0.1, 1] },
    Beehive: { color: [0.2, 0.8, 0.3, 1], scale: [1, 0.1, 1] },
    Flower: { color: [0.2, 0.2, 0.2, 1], scale: [1, 0.1, 1] },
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
    height: 28,
    // Map to load, from the address: http://localhost:5173/?map=2023
    map: (new URLSearchParams(window.location.search).get('map') ?? '2021') + '_base.txt'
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
 * Sends new settings (spawnEvery, beesPerSpawn, replanAfter) to the running model.
 */
export async function setSettings(settings: { spawnEvery?: number; beesPerSpawn?: number; replanAfter?: number }) {
    try {
        let response = await fetch(agent_server_uri + "settings", {
            method: 'POST',
            headers: { 'Content-Type':'application/json' },
            body: JSON.stringify(settings)
        });
        if (response.ok) {
            let result = await response.json();
            console.log(result.message);
        }
    } catch (error) {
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

            // Bees are created and removed during the simulation, so
            // compare the ones in the server with the ones in the scene
            const ids = new Set<string>();
            for (const agent of result.positions) {
                ids.add(agent.id);
                const current_agent = agents.find((object3d) => object3d.id == agent.id);

                if (current_agent == undefined) {
                    // A new bee: bee model, sitting on top of the road
                    const newAgent = scene.duplicateObject(name + agent.id, name, [1, 1, 1, 1]);
                    newAgent.model = models.bee;
                    newAgent.id = agent.id;
                    newAgent.transforms.s.x = 0.7;
                    newAgent.transforms.s.y = 0.7;
                    newAgent.transforms.s.z = 0.7;
                    newAgent.setPosition(agent.x, 0.1, agent.z);
                    // Store the initial position
                    newAgent['oldPosArray'] = newAgent.posArray;
                    agents.push(newAgent);
                } else {
                    // Update the position of an existing bee
                    current_agent.oldPosArray = current_agent.posArray;
                    // Face the direction of the move. The bee model looks to -z
                    const dx = agent.x - current_agent.posArray[0];
                    const dz = agent.z - current_agent.posArray[2];
                    if (dx != 0 || dz != 0) {
                        const first = current_agent.heading == undefined;
                        current_agent.heading = Math.atan2(-dx, -dz);
                        if (first) {
                            current_agent.transforms.rr.y = current_agent.heading;
                        }
                    }
                    current_agent.setPosition(agent.x, 0.1, agent.z);
                }
            }

            // Remove the bees that reached their beehive
            for (let i = agents.length - 1; i >= 0; i--) {
                if (!ids.has(agents[i].id)) {
                    agents.splice(i, 1);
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
 * Adds one object of the map to the scene, with a 3D model or as a cube.
 */
function addMapObject(
    scene: Scene,
    name: string,
    color: Color,
    scale: [number, number, number],
    position: [number, number, number],
    model?: Model,
) {
    const object = scene.duplicateObject(name + "map" + mapCells.length, name, color);
    object.model = model;
    object.transforms.s.x = scale[0];
    object.transforms.s.y = scale[1];
    object.transforms.s.z = scale[2];
    object.setPosition(...position);
    mapCells.push(object);
}

/*
 * Changes the look of a traffic light: red is the flower, green is the
 * emerald and yellow is the honey bottle.
 */
function setLightColor(light: Object3DProgram, color: string) {
    const lightModels: Record<string, string> = {
        red: 'flower', green: 'emerald', yellow: 'honey',
    };
    light.model = models[lightModels[color]];
}

/*
 * Retrieves the color of the traffic lights from the server.
 */
export async function getLights() {
    try {
        let response = await fetch(agent_server_uri + "getLights");

        if (response.ok) {
            let result = await response.json();
            for (const light of result.lights) {
                const object = lights.get(light.id);
                if (object != undefined) {
                    setLightColor(object, light.color);
                }
            }
        }

    } catch (error) {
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
                if (cell.type == "Road") {
                    // The road is a flat grass block, tinted with the color
                    // of its direction
                    const tint = roadColors[cell.direction].map(c => 0.3 + 0.7 * c) as Color;
                    addMapObject(scene, name, tint, [1, 0.1, 1], [cell.x, 0, cell.z], models.block);
                    continue;
                }

                // A tile under the cell
                const style = cellStyle[cell.type];
                addMapObject(scene, name, style.color, style.scale,
                             [cell.x, style.scale[1] / 2, cell.z]);

                // The 3D model on top of the tile
                const cellModel = cellModels[cell.type];
                const size = cellModel.size;
                addMapObject(scene, name, [1, 1, 1, 1], [size, size, size],
                             [cell.x, style.scale[1], cell.z], models[cellModel.model]);

                // Keep the traffic lights, to change their color
                if (cell.type == "Flower") {
                    const light = mapCells[mapCells.length - 1];
                    lights.set(cell.id, light);
                    setLightColor(light, cell.color);
                }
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
            let result = await response.json();
            status.step = result.currentStep;
            // Retrieve the updated agent positions
            await getAgents(scene, name);
            await getLights();
            // Log a message indicating that the agents have been updated
            //console.log("Updated agents");
        }

    } catch (error) {
        // Log any errors that occur during the request
        console.log(error);
    }
}
