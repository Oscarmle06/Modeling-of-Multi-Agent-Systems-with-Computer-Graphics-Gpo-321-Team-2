/*
 * Scenery: how every 3D design appears in the map.
 * The models, the sizes and the chances are all here, so a design can be
 * changed in this file only.
 *
 * All the objects of the same kind have the same size in every map.
 * A cell of the map is 1 x 1. Each model is first scaled so its longest side
 * is 1 (see obj_model.ts), and then multiplied by the size written here.
 */

import { type Color } from './color.ts';

// Where each 3D model is, inside public/models (the same folders as 3Dmodels/).
// Every model of this list is loaded by loadModels in random_agents.ts
export const modelFiles: Record<string, string> = {
    grass: 'road/minecraft-grass-block/Grass_Block.obj',
    cobblestone: 'road/minecraft-cobblestone/Mineways2Skfb.obj',
    tree: 'obstacles/minecraft-tree/Mineways2Skfb.obj',
    bigTree: 'obstacles/big-tree/Mineways2Skfb.obj',
    house: 'obstacles/small-house/Mineways2Skfb.obj',
    tower: 'obstacles/nice-tower/Mineways2Skfb.obj',
    beehive: 'destiny/beehive/beehive.obj',
    flower: 'traffic-light/minecraft_poppy_flower/minecraft_poppy_flower.obj',
    emerald: 'traffic-light/minecraft_emerald/minecraft_emerald.obj',
    honey: 'traffic-light/botella-de-miel-minecraft/honey_bottle.obj',
    bee: 'agent/bee_minecraft/bee_minecraft.obj',
};

// The sky is loaded apart, because its texture is smoothed
export const skyFile = 'sky/skybox_minecraft_daylight/skybox_minecraft_daylight.obj';


/* GROUND
 * Every cell of the map has a flat block under it. It is grass, except under the
 * traffic lights, where it is cobblestone. Everything else stands on top.
 */
export const ground = { model: 'grass', lightModel: 'cobblestone', height: 0.1 };

/* ROADS
 * The grass of a road is tinted with a color that depends on its direction.
 * The grass of the obstacles and the beehives is not tinted.
 */
const roadColors: Record<string, Color> = {
    Right: [0.2, 0.55, 0.9, 1],
    Left: [0.95, 0.6, 0.15, 1],
    Up: [0.6, 0.4, 0.85, 1],
    Down: [0.2, 0.75, 0.65, 1],
};

// The tint of the grass of a road: its color, a bit lighter so the grass still shows
export function roadTint(direction?: string): Color {
    if (direction == undefined || roadColors[direction] == undefined) {
        return [1, 1, 1, 1];
    }
    return roadColors[direction].map(c => 0.3 + 0.7 * c) as Color;
}


/* OBSTACLE CELLS (the blocks between the streets)
 * Each object covers a square of cells x cells. An object has the same size every
 * time it is used with the same number of cells. The tower is thin, so it does not
 * fill all its square.
 * cells: the side of the square. size: the size of the model (see the top).
 *
 * For each free obstacle cell, three tiers are tried, from the biggest to the smallest:
 * big objects (4 x 4), small objects (2 x 2), and fillers (1 x 1). A tier is skipped
 * if its square does not fit, so no obstacle cell stays empty. The blocks of the
 * maps are thin, so most of the cells are filled by the small objects and the fillers.
 * There are few places where a big object fits, so the big objects take turns in the
 * order of their list: the first place gets the tower, the second the house, the third
 * the big tree, the fourth the tower again, and so on. The small objects and the
 * fillers are chosen with the position of the cell.
 */
export const bigObjects: { model: string, cells: number, size: number }[] = [
    { model: 'tower', cells: 4, size: 6 },
    { model: 'house', cells: 4, size: 3.8 },
    { model: 'bigTree', cells: 4, size: 3.8 },
];
export const smallObjects: { model: string, cells: number, size: number }[] = [
    { model: 'house', cells: 2, size: 1.9 },
    { model: 'tower', cells: 2, size: 3.6 },
    { model: 'bigTree', cells: 2, size: 1.9 },
    { model: 'tree', cells: 2, size: 2 },
];
// For the cells that are left (the blocks that are only 1 cell wide, or around a beehive)
export const fillers: { model: string, cells: number, size: number }[] = [
    { model: 'tree', cells: 1, size: 1.3 },
    { model: 'bigTree', cells: 1, size: 1.1 },
];


/* OTHER ELEMENTS (one cell each) */
export const beehive = { model: 'beehive', size: 0.9 };
// Traffic light: the model that shows each color
export const trafficLight = { size: 1, red: 'flower', green: 'emerald', yellow: 'honey' };
export const bee = { model: 'bee', size: 0.7 };


// A number from the position of a cell, always the same for that cell
function cellHash(x: number, z: number): number {
    return Math.abs((x * 73856093) ^ (z * 19349663));
}

// True if the square of cells x cells that starts at (x, z) is all free
function fits(free: Set<string>, x: number, z: number, cells: number): boolean {
    for (let dx = 0; dx < cells; dx++) {
        for (let dz = 0; dz < cells; dz++) {
            if (!free.has((x + dx) + ',' + (z + dz))) {
                return false;
            }
        }
    }
    return true;
}

// Decides what goes on the obstacle cells: big objects and small objects, each
// one covering a square of cells. Returns the model, the size and the center.
export function planObstacles(obstacles: { x: number, z: number }[]) {
    const free = new Set(obstacles.map(c => c.x + ',' + c.z));   // cells with nothing yet
    const sorted = [...obstacles].sort((a, b) => a.z - b.z || a.x - b.x);
    const plan: { model: string, size: number, x: number, z: number }[] = [];
    let bigPlaced = 0;   // how many big objects there are, to take turns

    for (const cell of sorted) {
        if (!free.has(cell.x + ',' + cell.z)) {
            continue;   // it is already under something
        }

        // A big object if it fits. If not, a small one if it fits. If not, a filler
        const big = bigObjects[bigPlaced % bigObjects.length];
        const small = smallObjects[cellHash(cell.z, cell.x) % smallObjects.length];
        const filler = fillers[cellHash(cell.x + 7, cell.z + 3) % fillers.length];
        let item;
        if (fits(free, cell.x, cell.z, big.cells)) {
            item = big;
            bigPlaced = bigPlaced + 1;
        } else if (fits(free, cell.x, cell.z, small.cells)) {
            item = small;
        } else {
            item = filler;
        }

        // The cells of the object are not free anymore
        for (let dx = 0; dx < item.cells; dx++) {
            for (let dz = 0; dz < item.cells; dz++) {
                free.delete((cell.x + dx) + ',' + (cell.z + dz));
            }
        }
        // The object is centered on its square of cells
        const middle = (item.cells - 1) / 2;
        plan.push({ model: item.model, size: item.size,
                    x: cell.x + middle, z: cell.z + middle });
    }
    return plan;
}
