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
    Flower agent. Replaces the traffic light: when the state is False (red)
    the flower is visible and bees stop; when True (green) it is invisible.
    """
    def __init__(self, model, cell, state = False, timeToChange = 10):
        """
        Creates a new flower.
        Args:
            model: Model reference for the agent
            cell: The initial position of the agent
            state: True = green, False = red
            timeToChange: After how many step should the traffic light change color 
        """
        super().__init__(model)
        self.cell = cell
        self.state = state
        self.timeToChange = timeToChange

    @property
    def visible(self):
        """True when the light is red (state False): the flower is shown."""
        return not self.state

    def step(self):
        """ 
        To change the state (green or red) of the traffic light in case you consider the time to change of each traffic light.
        """
        if self.model.steps % self.timeToChange == 0:
            self.state = not self.state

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
