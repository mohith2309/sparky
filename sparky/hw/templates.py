# Project ideas: where the Prototype Lab starts. Each one is a real build with
# the parts it needs and the boards that suit it, so "I want a parking sensor"
# becomes wiring, a parts list, code and a flash in a few clicks.

from dataclasses import dataclass


@dataclass(frozen=True)
class Idea:
    id: str
    name: str
    blurb: str
    parts: tuple
    boards: tuple          # good boards for it, best first
    learn: str             # what you learn building it
    level: int = 1         # 1 easy, 2 medium, 3 hard


IDEAS = (
    Idea("blink", "Blink", "One LED that blinks. Every maker starts here.",
         ("led",), ("uno", "pico", "esp32"), "outputs and timing"),
    Idea("night_light", "Night light", "An LED that turns on when the room gets dark.",
         ("light", "led"), ("uno", "pico", "esp32"), "reading a sensor, making a decision"),
    Idea("reaction", "Reaction game", "Two buttons, two LEDs, a buzzer. Who presses first?",
         ("button", "button", "led", "led", "buzzer"), ("uno", "pico"),
         "inputs, timing and fair play", 2),
    Idea("servo_dial", "Servo dial", "Turn a knob and a servo arm follows it.",
         ("knob", "servo"), ("uno", "pico", "esp32"), "mapping one range onto another"),
    Idea("parking", "Parking sensor", "Beeps faster as something gets closer, like a car.",
         ("sonar", "buzzer", "led"), ("uno", "esp32", "pico"), "measuring distance with sound",
         2),
    Idea("weather", "Weather station", "Temperature and humidity on a little screen.",
         ("dht11", "oled"), ("esp32", "pico_w", "uno"), "sensors, screens and libraries", 2),
    Idea("disco", "Disco lights", "A NeoPixel strip with patterns, a button to change them.",
         ("neopixel", "button"), ("pico", "esp32", "uno"), "colour, loops and patterns", 2),
    Idea("robot", "Robot car", "Two motors and an eye that stops before walls.",
         ("motor", "motor", "sonar"), ("esp32", "uno"), "motors, power and decisions", 3),
    Idea("plant", "Plant buddy", "A light sensor and a screen that says how your plant feels.",
         ("light", "oled", "led"), ("pico_w", "esp32"), "turning numbers into feelings", 2),
    Idea("alarm", "Room alarm", "A relay switches a lamp on when someone walks past.",
         ("sonar", "relay", "buzzer"), ("uno", "esp32"), "controlling bigger things safely", 3),
)
BY_ID = {i.id: i for i in IDEAS}


def get(idea_id):
    if idea_id not in BY_ID:
        raise KeyError(f"No idea called '{idea_id}'. Try: {', '.join(BY_ID)}")
    return BY_ID[idea_id]
