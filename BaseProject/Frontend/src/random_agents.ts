/*
 * Drawing multiple objects to represent the agents from the Python server
 * Using the custom Object3D class.
 *
 * The scene shows colored cubes.
 *
 * Requires running the server from the TC2008B repo:
 * TC2008B/BaseProject/TrafficBackend/city_server.py
 *
 * Gilberto Echeverria
 * 2026-09-04
 */


'use strict';

import * as twgl from 'twgl-base.js';
import GUI, { type Controller } from 'lil-gui';
import { M4, V3, type Mat4, type Vec3 } from '../libs/3d-lib';
import { Scene } from '../libs/scene_multi_shader.js';
import { randomColor } from '../libs/color.ts';
import { Object3DProgram } from '../libs/object3d_multi_shader.ts';
import { Camera3D } from '../libs/camera3d.ts';
import { cubeFaceColors } from '../libs/shapes.ts';
import { loadModel, type Model } from '../libs/obj_model.ts';

// Functions and arrays for the communication with the API
import { agents, mapCells, mapSize, models, status, initAgentsModel,
         update, getAgents, getMap, setSettings, animation } from '../libs/api_connection.js';

// Define the shader code, using GLSL 3.00
import vsColorGLSL from '../assets/shaders/vs_color.glsl?raw';
import fsColorGLSL from '../assets/shaders/fs_color.glsl?raw';
import vsModelGLSL from '../assets/shaders/vs_model.glsl?raw';
import fsModelGLSL from '../assets/shaders/fs_model.glsl?raw';

import { modelFiles, skyFile } from '../libs/scenery.ts';

// Distance from the camera to the sky. It must be smaller than the far plane of the camera (200)
const SKY_RADIUS = 100;

class APIConnectionScene extends Scene {

    // Variable for the scene settings
    settings = {
        // Speed in degrees
        rotationSpeed: {
            x: 10,
            y: 10,
            z: 10,
        },
        updateDelay: 20,
        // Steps between bee spawns; must match the server default (10)
        spawnEvery: 10,
        // Bees created at each corner per spawn; must match the server default (4)
        beesPerSpawn: 4,
        // Steps blocked before a bee looks for another route; must match the server default (2)
        replanAfter: 2,
    };

    // Duration of the animation in milliseconds
    camera: Camera3D;
    object: Object3DProgram;
    sky!: Object3DProgram;   // the sphere of the sky, created in loadModels
    // True while a step is being requested to the server
    updating: boolean = false;

    constructor(gl: WebGL2RenderingContext) {
        super(gl, {
            color: {vs: vsColorGLSL, fs: fsColorGLSL},
            model: {vs: vsModelGLSL, fs: fsModelGLSL},
        });

        // Configure the camera for this scene
        this.camera = new Camera3D(
            0,              // ID
            10,             // Distance to target
            4,              // Azimut
            0.8,              // Elevation
            [0, 0, 10],
            [0, 0, 0]);
        // Place the camera in a different position, where it can view the scene
        this.camera.panOffset = [0, 8, 0];
        // Make the camera respond to keyboard events
        this.camera.setupControls();

        // Create a base cube object to be replicated in the scene
        this.object = this.addObject('cube', 'color', cubeFaceColors(0.5), randomColor());
    }

    prepareObject(object: Object3DProgram, viewProjectionMatrix: Mat4, position?: Vec3): void {
        // Get the WebGL context and program info

        // Prepare the vector for translation and scale
        const v3_tra: Vec3 = position ?? object.posArray;
        const v3_sca: Vec3 = object.scaArray;

        // Create the individual transform matrices
        const scaMat: Mat4 = M4.scale(v3_sca);
        const rotXMat: Mat4 = M4.rotationX(object.transforms.rr.x);
        const rotYMat: Mat4 = M4.rotationY(object.transforms.rr.y);
        const rotZMat: Mat4 = M4.rotationZ(object.transforms.rr.z);
        const traMat: Mat4 = M4.translation(v3_tra);

        // Create the composite matrix with all transformations
        let transforms: Mat4 = M4.identity();
        transforms = M4.multiply(scaMat, transforms);
        transforms = M4.multiply(rotXMat, transforms);
        transforms = M4.multiply(rotYMat, transforms);
        transforms = M4.multiply(rotZMat, transforms);
        transforms = M4.multiply(traMat, transforms);

        // Apply the projection to the final matrix for the
        // World-View-Projection
        const wvpMat: Mat4 = M4.multiply(viewProjectionMatrix, transforms);

        // The matrix to be used for normal transformations
        const normalMat = M4.transpose(M4.inverse(transforms));

        let uniforms = {
            u_world: transforms,
            u_worldViewProjection: wvpMat,
            u_worldInverseTransform: normalMat,
            u_ambientColor: object.color,
            u_diffuseColor: object.color,
            u_specularColor: object.color,
            u_shininess: object.shininess,
            u_unlit: object.unlit ? 1 : 0,
        }

        if (object.model) {
            this.drawModel(object.model, uniforms, object.color);
        } else {
            this.drawObject('cube', uniforms);
        }
    }

    // Load the 3D models
    async loadModels(): Promise<void> {
        const program = this.getProgram('model');
        // Every model of modelFiles (see api_connection.ts)
        for (const name of Object.keys(modelFiles)) {
            models[name] = await loadModel(this.gl, program, '/models/' + modelFiles[name]);
        }

        // The sky: a big sphere with the sky texture, smoothed and without light
        models.sky = await loadModel(this.gl, program, '/models/' + skyFile, true);
        this.sky = this.duplicateObject('sky', 'cube', [1, 1, 1, 1]);
        this.sky.model = models.sky;
        this.sky.unlit = true;
        // The model has size 1, so this makes a sphere of radius SKY_RADIUS (the camera sees up to 200)
        this.sky.transforms.s = { x: 2 * SKY_RADIUS, y: 2 * SKY_RADIUS, z: 2 * SKY_RADIUS };
    }

    // Draw the sky around the camera, behind everything else
    renderSky(viewProjectionMatrix: Mat4): void {
        const { gl } = this;
        const camera = this.camera.posArray as unknown as Vec3;
        // The base of the model is at y = 0, so the sphere starts SKY_RADIUS below the camera
        const position = V3.create(camera[0], camera[1] - SKY_RADIUS, camera[2]);
        gl.depthMask(false);   // the sky does not hide anything drawn after it
        this.prepareObject(this.sky, viewProjectionMatrix, position);
        gl.depthMask(true);
    }

    // Draw a 3D model, one part for each material
    drawModel(model: Model, uniforms: Record<string, unknown>, tint: number[]): void {
        const { gl } = this;
        gl.useProgram(model.programInfo.program);
        // The planes of the models can be seen from both sides
        gl.disable(gl.CULL_FACE);
        twgl.setUniforms(model.programInfo, uniforms);   // the same for all the parts
        for (const part of model.parts) {
            twgl.setUniforms(model.programInfo, {
                u_diffuseColor: part.color.map((c, i) => c * tint[i]),
                u_texture: part.texture,
            });
            gl.bindVertexArray(part.vao);
            twgl.drawBufferInfo(gl, part.bufferInfo);
        }
        gl.enable(gl.CULL_FACE);
    }

    // Function to do the actual display of the scene
    async render(deltaTime: number): Promise<number> {
        const { gl } = this;

        // Clear the canvas
        gl.clearColor(0, 0, 0, 1);
        gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);

        // Tell webgl to cull faces
        gl.enable(gl.CULL_FACE);
        gl.enable(gl.DEPTH_TEST);

        // Scene uniforms
        const globalUniforms = {
            u_viewWorldPosition: this.camera.posArray,
        }
        // Set the global uniforms for all the programs used
        for (const [_name, program] of this.programs) {
            gl.useProgram(program.program);
            twgl.setUniforms(program, globalUniforms);
        }

        // Check for camera keys and update the camera position
        this.camera.checkKeys();
        const viewProjectionMatrix = this.camera.setupViewProjection(gl);

        this.renderSky(viewProjectionMatrix);
        this.renderMap(viewProjectionMatrix, deltaTime);
        this.renderAgents(viewProjectionMatrix, deltaTime);

        // Ask for the next step in the background, so the drawing never waits for the
        // server. Only one request at a time, whatever the update delay is
        // The server says when the simulation is over (no more bees can be added)
        if (!this.updating && !status.finished
            && performance.now() - Math.max(animation.start, animation.requested) >= this.settings.updateDelay) {
            this.updating = true;
            update(this, 'cube').finally(() => { this.updating = false; });
        }

        return 0;
    }

    renderMap(
        viewProjectionMatrix: Mat4,
        deltaTime: number
    ): void {
        for (const object of mapCells) {
                this.prepareObject(object, viewProjectionMatrix);
        }

    }

    renderAgents(
        viewProjectionMatrix: Mat4,
        deltaTime: number
    ): void {
        // How far the bees are between their old and their new cell
        // The move lasts until the next step arrives: the delay plus the time of the request
        const duration = this.settings.updateDelay + animation.took;
        const t = duration > 0 ? Math.min((performance.now() - animation.start) / duration, 1) : 1;

        for (const object of agents) {
            const from = object.oldPosArray as unknown as Vec3;
            const to = object.posArray as unknown as Vec3;
            const position = V3.create(
                from[0] + (to[0] - from[0]) * t,
                from[1] + (to[1] - from[1]) * t,
                from[2] + (to[2] - from[2]) * t);

            // Turn smoothly towards the direction of the move, the short way
            if (object.heading != undefined) {
                let diff = object.heading - object.transforms.rr.y;
                diff = Math.atan2(Math.sin(diff), Math.cos(diff));
                object.transforms.rr.y += diff * Math.min(deltaTime / 150, 1);
            }

            this.prepareObject(object, viewProjectionMatrix, position);
        }

    }

    // Add a short explanation under a control of the panel
    addNote(controller: Controller, text: string) {
        const note = document.createElement('p');
        note.className = 'controlNote';
        note.textContent = text;
        controller.domElement.after(note);
    }

    // Setup UI controls of the simulation
    setupUI() {
        const gui = new GUI({ width: 300 });

        const simFolder = gui.addFolder('Simulation settings')

        const delay = simFolder.add( this.settings, 'updateDelay', 0, 2000)
            .name('Step delay (ms)')
        this.addNote(delay, 'Pause before asking for the next step, in milliseconds. ' +
            'Higher = slower simulation.')

        // Bees appear every N steps; changes apply to the running model
        const spawn = simFolder.add( this.settings, 'spawnEvery', 1, 100, 1)
            .name('Spawn every (steps)')
            .onChange((value: number) => setSettings({ spawnEvery: value }))
        this.addNote(spawn, 'New bees appear once every this many steps. ' +
            'Higher = new bees less often.')

        const perCorner = simFolder.add( this.settings, 'beesPerSpawn', 1, 10, 1)
            .name('Bees per corner')
            .onChange((value: number) => setSettings({ beesPerSpawn: value }))
        this.addNote(perCorner, 'Bees added at each of the 4 corners on every spawn ' +
            '(fewer if the way is blocked). Higher = more traffic.')

        // The server uses look ahead, so a bee 2 cells ahead also counts
        const replan = simFolder.add( this.settings, 'replanAfter', 1, 10, 1)
            .name('Replan after (steps)')
            .onChange((value: number) => setSettings({ replanAfter: value }))
        this.addNote(replan, 'Steps a bee stays blocked, with another bee 1 or 2 cells ahead, ' +
            'before it looks for a new route. Higher = waits longer. ' +
            'Any bee stuck for 20 steps also looks for one.')

        // Step of the simulation, to check the time of the traffic lights
        const step = simFolder.add( status, 'step')
            .name('Current step')
            .listen().disable()
        this.addNote(step, 'Steps simulated since the model started (read only).')

        const finished = simFolder.add( status, 'finished')
            .name('Finished')
            .listen().disable()
        this.addNote(finished, 'Turns on when no more bees can be added at any corner. ' +
            'The simulation stops then (read only).')

        const contest = simFolder.add( status, 'contest')
            .name('Contest API')
            .listen().disable()
        this.addNote(contest, 'Answer of the last request sent to the contest, every 10 steps ' +
            '(read only).')
    }
}

/*
 * Main function to initialize the WebGL context, create the scene, and set up the UI.
 */
async function main(): Promise<number> {
    const canvas = document.querySelector('canvas');
    if (!canvas) {
        throw new Error('No canvas element found in the document');
    }

    const gl = canvas.getContext('webgl2');
    if (!gl) {
        throw new Error('WebGL2 is not supported by this browser');
    }

    const scene = new APIConnectionScene(gl);

    // Load the 3D models
    await scene.loadModels();

    // Initialize the agents model
    await initAgentsModel();

    // Get the agents and the map
    await getAgents(scene, 'cube');
    await getMap(scene, 'cube');

    // Center the camera on the map
    scene.camera.panOffset = [mapSize.width / 2, 0, mapSize.height / 2];
    scene.camera.distance = Math.max(mapSize.width, mapSize.height);

    scene.setupUI();
    scene.draw(0);

    return 0;
}

main()
