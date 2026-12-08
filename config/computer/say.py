"""What ends a chain of actions, with the reason Claude reads."""


class Stop(Exception):
    pass
