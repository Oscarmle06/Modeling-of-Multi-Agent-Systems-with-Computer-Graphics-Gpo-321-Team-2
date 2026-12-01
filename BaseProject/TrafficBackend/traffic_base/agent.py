import heapq
import networkx as nx
from mesa.discrete_space import CellAgent, FixedAgent

NEIGHBORS = [(1, 0), (-1, 0), (0, 1), (0, -1)]

# When a bee looks for another route, a cell with a bee costs this much more
BEE_PENALTY = 10

# Costs of the smart routes (CityModel with smart_routing=True). All of them are in steps.
# A stopped bee in a cell, or in the next 2 cells of its street, costs QUEUE_WEIGHT, up to QUEUE_MAX
QUEUE_WEIGHT = 2
QUEUE_MAX = 6
# Extra cost of the cell that keeps blocking the bee
BLOCK_PENALTY = 4
# Steps blocked by a bee before the bee looks for another route
BLOCKED_STEPS = 2
# A bee also looks for another route every REPLAN_EVERY steps
REPLAN_EVERY = 5
# The new route must be at least MIN_GAIN steps cheaper than the old one
MIN_GAIN = 2


def manhattan(a, b):
    """Heuristic for A*: Manhattan distance, which never overestimates on the grid."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def has_bee(model, coord):
    """True if there is a bee on the cell at coord."""
    for agent in model.grid[coord].agents:
        if isinstance(agent, Bee):
            return True
    return False


class Bee(CellAgent):
    """
    Bee agent. It is the vehicle of the simulation.
    It follows the direction of the road on the cell where it stands, so it
    turns when the road turns. It stops before a red flower or another bee,
    and it is removed when it reaches its destination beehive.
    If other bees block it for some steps, it looks for another route.
    """
    DIRECTIONS = {"Right": (1, 0), "Left": (-1, 0), "Up": (0, 1), "Down": (0, -1)}

    def __init__(self, model, cell):
        """
        Creates a new bee. Its destination is a random beehive that A* can reach from its cell.
        Args:
            model: Model reference for the agent
            cell: The initial position of the agent
        """
        super().__init__(model)
        self.cell = cell
        # Any beehive except the one the bee spawns in, and that A* can reach from here.
        reachable = [
            b for b in model.beehives
            if b.cell is not cell
            and route_from(model, cell.coordinate, b.cell.coordinate) is not None
        ]
        self.destination = self.random.choice(reachable) if reachable else None

        # Steps that the bee has been blocked by another bee
        self.waiting = 0
        # Steps in a row that the bee has not moved, for any reason
        self.idle = 0
        # Steps since the route was last calculated
        self.since_plan = 0

        # The route is saved, so a new route is not forgotten on the next step
        self.path = self.route()
        if model.smart_routing and self.destination is not None:
            self.path = smart_route(model, cell.coordinate, self.destination.cell.coordinate, {})[0]

    def route(self, cost="weight"):
        """
        Returns the A* route (list of coordinates) to the destination, or None.
        With the default cost, every cell costs 1.
        """
        if self.destination is None:
            return None
        return route_from(self.model, self.cell.coordinate, self.destination.cell.coordinate, cost)

    def traffic_cost(self, start, end, data):
        """Cost of moving into the cell end: more expensive if there is a bee."""
        if has_bee(self.model, end):
            return 1 + BEE_PENALTY
        return 1

    def can_enter(self, cell):
        is_street = any(isinstance(a, (Road, Flower)) for a in cell.agents)
        if not is_street and cell is not self.destination.cell:
            return False
        for agent in cell.agents:
            if isinstance(agent, Flower) and agent.visible:
                return False
            if isinstance(agent, Bee):
                return False
        return True

    def move(self):
        """
        Moves one cell along its route, if the next cell allows it. After being blocked
        by a bee for replan_after steps, it looks for a route that avoids other bees.
        Waiting for a red flower does not count.
        With smart_routing, see replan.
        """
        if not self.path:
            return
        if self.model.smart_routing and self.since_plan >= REPLAN_EVERY:
            self.replan()
        next_cell = self.model.grid[self.path[0]]
        if self.can_enter(next_cell):
            self.cell = next_cell
            self.path.pop(0)
            self.waiting = 0
            self.idle = 0
            self.since_plan = self.since_plan + 1
        else:
            self.idle = self.idle + 1
            if has_bee(self.model, self.path[0]):
                self.waiting = self.waiting + 1
                if self.model.smart_routing:
                    if self.waiting >= BLOCKED_STEPS:
                        self.replan(self.path[0])
                        self.waiting = 0
                elif self.waiting >= self.model.replan_after:
                    self.path = self.route(self.traffic_cost)
                    self.waiting = 0

    def replan(self, blocked=None):
        """
        Smart routes: looks for a route that costs less, counting the queues and the
        wait for the traffic lights. blocked is the cell that is blocking the bee, if any.
        The bee only changes routes if the new one is at least MIN_GAIN steps cheaper.
        """
        extra = {}
        if blocked is not None:
            extra[blocked] = BLOCK_PENALTY
        start = self.cell.coordinate
        new_path, new_cost = smart_route(self.model, start, self.destination.cell.coordinate, extra)
        if new_path is not None:
            old_cost = path_cost(self.model, start, self.path, extra)
            if new_cost + MIN_GAIN <= old_cost:
                self.path = new_path
        self.since_plan = 0

    def step(self):
        """
        Moves the bee, and removes it from the model when it reaches its destination.
        """
        self.move()
        if self.destination is not None and self.cell is self.destination.cell:
            self.remove()


def get_streets(model):
    """
    Returns two things: a dictionary with each street cell and its direction,
    and a list with the cells of the beehives.
    A traffic light has no arrow, so it takes the direction of the road that points into it.
    """
    streets = {}
    beehives = []
    for agent in model.agents:
        if isinstance(agent, Road):
            streets[agent.cell.coordinate] = agent.direction
        if isinstance(agent, Beehive):
            beehives.append(agent.cell.coordinate)

    for light in model.traffic_lights:
        x, y = light.cell.coordinate
        for name in Bee.DIRECTIONS:
            dx, dy = Bee.DIRECTIONS[name]
            if streets.get((x - dx, y - dy)) == name:
                streets[(x, y)] = name
                break

    return streets, beehives


def can_drive(streets, coord, neighbor):
    """
    A bee on the street at coord can drive into the street next to it (neighbor)
    only if that street is not behind it, is not the opposite lane,
    and does not point back at coord.
    """
    dx, dy = Bee.DIRECTIONS[streets[coord]]
    ndx, ndy = Bee.DIRECTIONS[streets[neighbor]]

    behind = (neighbor[0] - coord[0], neighbor[1] - coord[1]) == (-dx, -dy)
    opposite_lane = (ndx, ndy) == (-dx, -dy)
    points_back = (neighbor[0] + ndx, neighbor[1] + ndy) == coord

    return not (behind or opposite_lane or points_back)


def build_road_graph(model):
    """
    Builds the directed graph that A* searches. Each street cell links to the streets
    a bee can drive into, and to the beehives next to it. Beehives have no links going out.
    """
    streets, beehives = get_streets(model)

    graph = nx.DiGraph()
    graph.add_nodes_from(streets)
    graph.add_nodes_from(beehives)

    for coord in streets:
        for ox, oy in NEIGHBORS:
            neighbor = (coord[0] + ox, coord[1] + oy)
            if neighbor in beehives:
                graph.add_edge(coord, neighbor)
            elif neighbor in streets and can_drive(streets, coord, neighbor):
                graph.add_edge(coord, neighbor)
    return graph


def find_route(graph, start, goal, cost="weight"):
    """
    Shortest route from start to goal with A* (networkx) and the Manhattan heuristic.
    Returns the coordinates after start, or None if there is no route.
    """
    if not nx.has_path(graph, start, goal):
        return None
    path = nx.astar_path(graph, start, goal, heuristic=manhattan, weight=cost)
    return path[1:]


def is_road(model, coord):
    """True if coord is inside the map and has a road or a traffic light."""
    x, y = coord
    if x < 0 or x >= model.width or y < 0 or y >= model.height:
        return False
    for agent in model.grid[(x, y)].agents:
        if isinstance(agent, (Road, Flower)):
            return True
    return False


def route_from(model, start, goal, cost="weight"):
    """
    Route for a bee standing at start. A bee on a beehive (its spawn point) first steps
    onto the adjacent road that gives the shortest route.
    Returns the coordinates after start, or None.
    """
    on_beehive = False
    for b in model.beehives:
        if b.cell.coordinate == start:
            on_beehive = True

    if not on_beehive:
        return find_route(model.road_graph, start, goal, cost)

    best = None
    best_length = 0
    for ox, oy in NEIGHBORS:
        exit_cell = (start[0] + ox, start[1] + oy)
        if is_road(model, exit_cell):
            rest = find_route(model.road_graph, exit_cell, goal, cost)
            if rest is not None:
                candidate = [exit_cell] + rest
                length = len(candidate)
                if has_bee(model, exit_cell):
                    length = length + BEE_PENALTY
                if best is None or length < best_length:
                    best = candidate
                    best_length = length
    return best

def cell_cost(model, coord, steps_ahead, extra):
    """
    Cost, in steps, of a bee driving into the cell at coord, steps_ahead steps from now.
    - 1 for the step itself.
    - Queue: QUEUE_WEIGHT for each stopped bee in the cell and the next 2 cells of its street.
    - Traffic light: the steps to wait until it is green when the bee arrives.
    - Extra: any other cost given, like the cell that blocks the bee.
    """
    cost = 1 + extra.get(coord, 0)

    stopped = 0
    current = coord
    for _ in range(3):
        stopped = stopped + model.stopped.get(current, 0)
        if current not in model.streets:
            break
        dx, dy = Bee.DIRECTIONS[model.streets[current]]
        current = (current[0] + dx, current[1] + dy)
    cost = cost + min(QUEUE_MAX, QUEUE_WEIGHT * stopped)

    if coord in model.lights:
        cost = cost + model.lights[coord].wait_for_green(model.steps + steps_ahead)
    return cost


def path_cost(model, start, path, extra):
    """Total cost of driving along path, one cell after another."""
    total = 0
    for coord in path:
        total = total + cell_cost(model, coord, total, extra)
    return total


def smart_route(model, start, goal, extra):
    """
    A* with the costs of cell_cost. The cost of a cell depends on the step the bee arrives,
    so the cost so far is used as the time. It never costs less than 1 a cell,
    so the Manhattan heuristic still works.
    A bee on a beehive (its spawn point) can start on any adjacent road.
    Returns the route (the coordinates after start) and its cost, or (None, None).
    """
    graph = model.road_graph
    best = {}
    parent = {}
    heap = []

    if any(b.cell.coordinate == start for b in model.beehives):
        # Standing on a beehive: leave it through any adjacent road.
        # The start has cost 0, so the search never goes back into it.
        best[start] = 0
        parent[start] = None
        for ox, oy in NEIGHBORS:
            exit_cell = (start[0] + ox, start[1] + oy)
            if is_road(model, exit_cell):
                cost = cell_cost(model, exit_cell, 0, extra)
                best[exit_cell] = cost
                parent[exit_cell] = start
                heapq.heappush(heap, (cost + manhattan(exit_cell, goal), cost, exit_cell))
    else:
        best[start] = 0
        parent[start] = None
        heapq.heappush(heap, (manhattan(start, goal), 0, start))

    while heap:
        _, cost, current = heapq.heappop(heap)
        if cost > best[current]:
            continue
        if current == goal:
            path = []
            while parent[current] is not None:
                path.append(current)
                current = parent[current]
            path.reverse()
            return path, cost
        for neighbor in graph.successors(current):
            new_cost = cost + cell_cost(model, neighbor, cost, extra)
            if new_cost < best.get(neighbor, float("inf")):
                best[neighbor] = new_cost
                parent[neighbor] = current
                heapq.heappush(heap, (new_cost + manhattan(neighbor, goal), new_cost, neighbor))
    return None, None


class Flower(FixedAgent):
    """
    Flower agent. Replaces the traffic light. The color goes from green to
    yellow to red. The yellow is taken from the end of the green, so the
    total time of each color does not change.
    """
    # Steps of yellow, at the end of the green
    YELLOW = 2

    def __init__(self, model, cell, state = False, timeToChange = 10):
        """
        Creates a new flower.
        Args:
            model: Model reference for the agent
            cell: The initial position of the agent
            state: True = starts green, False = starts red
            timeToChange: After how many step should the traffic light change color 
        """
        super().__init__(model)
        self.cell = cell
        self.timeToChange = timeToChange
        # A cycle is red and then green, each lasting timeToChange steps.
        # To start in green, start half a cycle later.
        self.offset = timeToChange if state else 0
        self.color = "green" if state else "red"

    @property
    def state(self):
        """True only when the light is green."""
        return self.color == "green"

    @property
    def visible(self):
        """True when the light is not green: the flower is shown."""
        return not self.state

    def color_at(self, step):
        """The color the traffic light has at the given step of the model."""
        cycle = self.timeToChange
        position = (step + self.offset) % (2 * cycle)
        if position < cycle:
            return "red"
        if position >= 2 * cycle - self.YELLOW:
            return "yellow"
        return "green"

    def wait_for_green(self, step):
        """Steps to wait, from the given step, until the traffic light is green."""
        for wait in range(2 * self.timeToChange):
            if self.color_at(step + wait) == "green":
                return wait
        return 2 * self.timeToChange

    def step(self):
        """ 
        Sets the color of the traffic light, using the step of the model.
        """
        self.color = self.color_at(self.model.steps)

class Beehive(FixedAgent):
    """
    Beehive agent. Where each bee should go.
    """
    def __init__(self, model, cell):
        """
        Creates a new beehive agent
        Args:
            model: Model reference for the agent
            cell: The initial position of the agent
        """
        super().__init__(model)
        self.cell = cell

class Obstacle(FixedAgent):
    """
    Obstacle agent. Just to add obstacles to the grid.
    """
    def __init__(self, model, cell):
        """
        Creates a new obstacle.
        
        Args:
            model: Model reference for the agent
            cell: The initial position of the agent
        """
        super().__init__(model)
        self.cell = cell

class Road(FixedAgent):
    """
    Road agent. Determines where the cars can move, and in which direction.
    """
    def __init__(self, model, cell, direction= "Left"):
        """
        Creates a new road.
        Args:
            model: Model reference for the agent
            cell: The initial position of the agent
        """
        super().__init__(model)
        self.cell = cell
        self.direction = direction
