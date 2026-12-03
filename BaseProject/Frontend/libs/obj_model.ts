/*
 * Load a 3D model from an OBJ file (and its MTL file).
 * The model is split in parts, one for each material, so each part can be
 * drawn with its own color and texture.
 * The model is scaled to fit in a cube of size 1, centered in x and z,
 * with its base at y = 0.
 */

'use strict';

import * as twgl from 'twgl-base.js';

export interface ModelPart {
    bufferInfo: twgl.BufferInfo;
    vao: WebGLVertexArrayObject;
    color: number[];
    texture: WebGLTexture;
}

export interface Model {
    programInfo: twgl.ProgramInfo;
    parts: ModelPart[];
}

// Read a text file from the server
async function fetchText(url: string): Promise<string> {
    const response = await fetch(url);
    return await response.text();
}

// Read the color and texture file name of each material of an MTL file
function parseMtl(text: string): Record<string, { color: number[], map: string }> {
    const materials: Record<string, { color: number[], map: string }> = {};
    let current = '';
    for (const line of text.split('\n')) {
        const [key, ...values] = line.trim().split(/\s+/);
        if (key == 'newmtl') {
            current = values[0];
            materials[current] = { color: [1, 1, 1, 1], map: '' };
        } else if (key == 'Kd') {
            materials[current].color = [...values.map(Number), 1];
        } else if (key == 'map_Kd') {
            materials[current].map = values[0];
        }
    }
    return materials;
}

export async function loadModel(
    gl: WebGL2RenderingContext,
    programInfo: twgl.ProgramInfo,
    url: string,
    smooth = false,
): Promise<Model> {
    const folder = url.substring(0, url.lastIndexOf('/') + 1);
    const objText = await fetchText(url);

    const positions: number[][] = [];
    const texcoords: number[][] = [];
    const normals: number[][] = [];
    let materials: Record<string, { color: number[], map: string }> = {};

    // The data of each part, one for each material
    const data: Record<string, { p: number[], n: number[], t: number[] }> = {};
    let current = '';

    for (const line of objText.split('\n')) {
        const [key, ...values] = line.trim().split(/\s+/);
        if (key == 'mtllib') {
            materials = parseMtl(await fetchText(folder + values[0]));
        } else if (key == 'v') {
            positions.push(values.map(Number));
        } else if (key == 'vt') {
            texcoords.push(values.map(Number));
        } else if (key == 'vn') {
            normals.push(values.map(Number));
        } else if (key == 'usemtl') {
            current = values[0];
            data[current] ??= { p: [], n: [], t: [] };
        } else if (key == 'f') {
            // Each vertex is "position/texcoord/normal". Split the face in triangles
            // A negative index counts back from the last element read so far
            const lists = [positions, texcoords, normals];
            const vertices = values.map(v => v.split('/').map((i, k) =>
                i == '' ? NaN : (Number(i) < 0 ? lists[k].length + Number(i) : Number(i) - 1)));
            for (let i = 1; i < vertices.length - 1; i++) {
                for (const [p, t, n] of [vertices[0], vertices[i], vertices[i + 1]]) {
                    data[current].p.push(...positions[p]);
                    data[current].t.push(...(texcoords[t] ?? [0, 0]));
                    data[current].n.push(...(normals[n] ?? [0, 1, 0]));
                }
            }
        }
    }

    // Find the box that contains the model, to center it and scale it to size 1
    const min = [Infinity, Infinity, Infinity];
    const max = [-Infinity, -Infinity, -Infinity];
    for (const p of positions) {
        for (let i = 0; i < 3; i++) {
            min[i] = Math.min(min[i], p[i]);
            max[i] = Math.max(max[i], p[i]);
        }
    }
    const scale = 1 / Math.max(max[0] - min[0], max[1] - min[1], max[2] - min[2]);
    const center = [(min[0] + max[0]) / 2, min[1], (min[2] + max[2]) / 2];

    // A white pixel for the parts without texture
    const white = twgl.createTexture(gl, { src: [255, 255, 255, 255] });

    const parts: ModelPart[] = [];
    for (const name of Object.keys(data)) {
        const part = data[name];
        for (let i = 0; i < part.p.length; i++) {
            part.p[i] = (part.p[i] - center[i % 3]) * scale;
        }
        const bufferInfo = twgl.createBufferInfoFromArrays(gl, {
            a_position: { numComponents: 3, data: part.p },
            a_normal: { numComponents: 3, data: part.n },
            a_texcoord: { numComponents: 2, data: part.t },
        });
        const material = materials[name] ?? { color: [1, 1, 1, 1], map: '' };
        // Pixel art textures: no smoothing. With smooth, the texture is smoothed (like a sky)
        const filters = smooth ? {} : { min: gl.NEAREST, mag: gl.NEAREST };
        const texture = material.map == '' ? white : twgl.createTexture(gl, {
            src: folder + material.map,
            flipY: 1,
            ...filters,
            color: [255, 255, 255, 255],
        });
        parts.push({
            bufferInfo,
            vao: twgl.createVAOFromBufferInfo(gl, programInfo, bufferInfo),
            color: material.color,
            texture,
        });
    }

    return { programInfo, parts };
}
