from mesa.discrete_space import CellAgent, FixedAgent

class Bee(CellAgent):
    """
    Bee agent. It is the vehicle of the simulation.
    """
    def __init__(self, model, cell):
        """
        Creates a new bee.
        Args:
            model: Model reference for the agent
            cell: The initial position of the agent
        """
        super().__init__(model)
        self.cell = cell

    def move(self):
        """
        Determines if the agent can move in the direction that was chosen
        """
        if self.random.random() < 0.5:
            # Checks which grid cells are empty
            next_moves = self.cell.neighborhood.select(
                lambda cell: cell.is_empty)
            self.cell = next_moves.select_random_cell()
            self.steps_taken+=1

    def step(self):
        """ 
        Determines the new direction it will take, and then moves
        """
        pass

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

    def step(self):
        """ 
        Sets the color of the traffic light, using the step of the model.
        """
        cycle = self.timeToChange
        position = (self.model.steps + self.offset) % (2 * cycle)
        if position < cycle:
            self.color = "red"
        elif position >= 2 * cycle - self.YELLOW:
            self.color = "yellow"
        else:
            self.color = "green"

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
