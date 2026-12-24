# Demo guide

A short walk through the operator console and what each part shows.

[**Watch the recorded demo**](assets/demo.mp4) (GitHub plays it in the browser). It follows the steps below on the normal day scenario with seed 1337.

![Operator console with a waiting robot selected](assets/console.png)

## In one line

> A server-authoritative warehouse control brain and operator console: multi-robot fulfillment simulation, exclusive corridor tokens, take-over driving, explainable robot decisions, and swappable control policies.

## Try it yourself

Start the app with `make run` (or `.\run.ps1` on Windows) and open `http://localhost:5173/Automated-Warehouse/`. Set the speed to **2×** or **4×**. The first packages ship after about one simulated minute.

| Step | Do this | What it shows |
|------|---------|---------------|
| 1 | Watch the map | Python and FastAPI own the simulation, and React only draws it. Ticks run off the API loop, so the map stays smooth. |
| 2 | Watch the shaded one-way aisles | **Corridor ownership.** A three-cell segment with `R{id}` on it belongs to that robot. The others wait or step into a lay-by. |
| 3 | Click a robot, then use WASD | **Take-over.** The backend checks every step. Esc hands the robot back to the control system. |
| 4 | Read **Why this robot** | The robot's goal, what constrains it, the last decision about it, and what else influences it. Point at a row to highlight the robots involved. |
| 5 | Press **Pause** | Robots that are held up carry a label with the reason, such as `waiting corridor` or `yielding`. |
| 6 | **Compare policies** in the operations console | Two policies on the same scenario and seed for two simulated minutes each. It takes about 15 seconds. |
| 7 | **Pre-run** a few minutes, then drag the timeline | Simulates ahead as fast as possible and plays the result back. |
| 8 | Pick another scenario or number of robots and restart | Eight presets, from a normal day to a robot fault burst, with 4 to 24 robots. |

The same data is available over HTTP: `GET /health`, `GET /frame`, `GET /dashboard` (includes `influences[]`), `GET /compare` and `POST /robots/{id}/take`.
