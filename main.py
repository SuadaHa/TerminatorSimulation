
import tkinter as tk
from tkinter import messagebox
import random
import heapq
import csv
import json


# ENVIRONMENT
class Environment:
    def __init__(self, seed=42):
        self.width = self.height = 20
        self.exit = (19, 10)
        r = random.Random(seed)

        self.obstacles = {
            (x, y) for x in range(20) for y in range(20)
            if r.random() < 0.19
        }

        for p in (
            [(x, 14) for x in range(12, 20)] +
            [(19, y) for y in range(10, 15)] +
            [(12, 14), (10, 14), (12, 2), self.exit]
        ):
            self.obstacles.discard(p)

    def valid(self, p):
        return (0 <= p[0] < 20 and 0 <= p[1] < 20
                and p not in self.obstacles)

    def neighbours(self, p):
        x, y = p
        return [q for q in [(x+1,y),(x-1,y),(x,y+1),(x,y-1)]
                if self.valid(q)]

    def update(self):
        self.obstacles.discard(self.exit)


# AGENT
class Agent:
    def __init__(self, name, position, health, energy):
        self.name = name
        self.position = position
        self.health = health
        self.energy = energy
        self.damage = 0
        self.memory = {}
        self.objective = "Starting"
        self.state = "Starting"
        self.path_length = 0
        self.failed_movements = 0


# SIMULATION
class Simulation:
    def __init__(self, seed=42, improved=True):
        self.environment = Environment(seed)
        self.improved = improved

        self.john = Agent("John", (12,14), 100, 150)
        self.t800 = Agent("T-800", (10,14), 150, 180)
        self.t1000 = Agent("T-1000", (12,2), 120, 200)

        self.agents = [self.john, self.t800, self.t1000]
        self.steps = self.encounters = 0
        self.finished = False
        self.result = "RUNNING"
        self.stage = "Ready"
        self.max_steps = 250
        self.t800_intervention = -1
        self.t1000_detection = -1
        self.failed_movements = 0

    def distance(self, a, b):
        return abs(a[0]-b[0]) + abs(a[1]-b[1])

    # 1. PERCEPTION
    def perceive(self, agent):
        return {
            "john": self.john.position,
            "t800": self.t800.position,
            "t1000": self.t1000.position,
            "exit": self.environment.exit,
            "health": agent.health,
            "energy": agent.energy
        }

    # 2. INTERNAL STATE
    def update_memory(self, agent, view):
        agent.memory.update(view)
        agent.memory["last_position"] = agent.position

        if agent is self.t1000:
            if self.distance(agent.position, self.john.position) <= 15:
                agent.memory["last_seen_john"] = self.john.position
                if self.t1000_detection == -1:
                    self.t1000_detection = self.steps

    # 3. A* PATHFINDING
    def astar(self, agent, target, avoid=()):
        start = agent.position
        if start == target:
            return start

        avoid = set(avoid)
        queue = [(0, start)]
        costs = {start: 0}
        paths = {start: None}

        while queue:
            _, current = heapq.heappop(queue)
            if current == target:
                break

            for n in self.environment.neighbours(current):
                cost = costs[current] + 1 + (12 if n in avoid else 0)
                if cost < costs.get(n, float("inf")):
                    costs[n] = cost
                    paths[n] = current
                    priority = cost + self.distance(n, target)
                    heapq.heappush(queue, (priority, n))

        if target not in paths:
            return start

        current = target
        while paths[current] != start and paths[current] is not None:
            current = paths[current]
        return current

    def basic_move(self, agent, target):
        neighbours = self.environment.neighbours(agent.position)
        if not neighbours:
            return agent.position
        return min(neighbours, key=lambda p: self.distance(p, target))

    # 4. DECISION MAKING AND FSM
    def select_actions(self, views):
        john = self.john.position
        enemy = self.t1000.position
        guardian = self.t800.position
        danger = self.distance(john, enemy)

        self.john.state = (
            "CRITICAL SURVIVAL" if self.john.health < 40
            else "EVADING" if danger <= 5
            else "ESCAPING"
        )
        self.john.objective = self.john.state

        if self.t800.health <= 0:
            self.t800.state = "DISABLED"
        elif self.improved and danger <= 7:
            self.t800.state = "INTERCEPTING"
            if self.t800_intervention == -1:
                self.t800_intervention = self.steps
        else:
            self.t800.state = "FOLLOWING"
        self.t800.objective = self.t800.state

        last_seen = self.t1000.memory.get("last_seen_john", john)
        self.t1000.state = "HUNTING" if danger <= 15 else "SEARCHING"
        self.t1000.objective = self.t1000.state

        if self.improved:
            john_move = self.astar(self.john, self.environment.exit, [enemy])
        else:
            john_move = self.basic_move(self.john, self.environment.exit)

        if self.t800.health <= 0:
            t800_move = guardian
        elif self.improved:
            guards = self.environment.neighbours(john)
            guard = min(guards, key=lambda p: self.distance(p, enemy)) if guards else john
            t800_move = self.astar(self.t800, guard)
        else:
            t800_move = self.basic_move(self.t800, john)

        if self.improved:
            blocked = [guardian] + self.environment.neighbours(guardian)
            t1000_move = self.astar(self.t1000, last_seen, blocked)
        else:
            t1000_move = self.basic_move(self.t1000, john)

        return {
            self.john: john_move,
            self.t800: t800_move,
            self.t1000: t1000_move
        }

    # 5. ACTION EXECUTION
    def act(self, agent, destination):
        if destination == agent.position or agent.energy <= 0:
            agent.failed_movements += 1
            self.failed_movements += 1
            return
        agent.position = destination
        agent.energy -= 1
        agent.path_length += 1

    # 6. ENVIRONMENT UPDATE
    def update_environment(self):
        self.environment.update()

    # 7. CONSEQUENCES
    def consequences(self):
        john = self.john.position
        enemy = self.t1000.position
        guardian = self.t800.position

        if self.distance(john, enemy) <= 1:
            self.encounters += 1
            if self.distance(john, guardian) <= 1 and self.t800.health > 0:
                self.t800.health -= 10
                self.t1000.health -= 25
                self.t1000.damage += 25
                possible = self.environment.neighbours(enemy)
                if possible:
                    self.t1000.position = max(
                        possible, key=lambda p: self.distance(p, john))
                self.t800.objective = "INTERCEPTING"
            else:
                self.john.health -= 25

        if self.john.health <= 0:
            self.finish("JOHN DEFEATED")
        elif self.t1000.health <= 0:
            self.finish("T-1000 DEFEATED")
        elif john == self.environment.exit:
            self.finish("JOHN ESCAPED")
        elif self.john.energy <= 0:
            self.finish("JOHN EXHAUSTED")
        elif self.t1000.energy <= 0:
            self.finish("T-1000 ENERGY DEPLETED")

    # 8. ADAPTATION
    def adapt(self):
        if self.finished:
            return
        for agent in self.agents:
            agent.memory["last_seen_enemy"] = self.t1000.position
        if self.john.health < 40:
            self.john.objective = "CRITICAL SURVIVAL"
        if self.t800.health < 40:
            self.t800.objective = "CRITICALLY DAMAGED"
        if self.t1000.health < 40:
            self.t1000.objective = "DAMAGED - ADAPTING"

    # 9. NEXT DECISION
    def step(self):
        if self.finished:
            return

        self.stage = "1. Perception"
        views = {a: self.perceive(a) for a in self.agents}

        self.stage = "2. Internal State"
        for agent, view in views.items():
            self.update_memory(agent, view)

        self.stage = "3-4. Evaluation and Selection"
        actions = self.select_actions(views)

        self.stage = "5. Action Execution"
        for agent in self.agents:
            self.act(agent, actions[agent])

        self.stage = "6. Environment Update"
        self.update_environment()

        self.stage = "7. Consequences"
        self.consequences()

        self.stage = "8. Adaptation"
        self.adapt()

        self.steps += 1
        if self.steps >= self.max_steps and not self.finished:
            self.finish("TIME LIMIT")

        self.stage = "9. Next Decision"

    def finish(self, result):
        self.finished = True
        self.result = result


# EXPERIMENT RUNNER
class ExperimentRunner:
    @staticmethod
    def run(trials=30, improved=True):
        results = []

        for seed in range(trials):
            s = Simulation(seed, improved)
            while not s.finished:
                s.step()

            results.append({
                "seed": seed,
                "result": s.result,
                "steps": s.steps,
                "escape": s.result == "JOHN ESCAPED",
                "john_health": s.john.health,
                "encounters": s.encounters,
                "intervention_time": s.t800_intervention,
                "detection_time": s.t1000_detection,
                "failed_movements": s.failed_movements,
                "john_path_length": s.john.path_length
            })

        def average(key):
            return sum(r[key] for r in results) / trials

        def recorded_average(key):
            values = [r[key] for r in results if r[key] >= 0]
            return sum(values) / len(values) if values else None

        escaped = sum(r["escape"] for r in results)

        summary = {
            "version": "Improved AI" if improved else "Basic AI",
            "total_trials": trials,
            "successful_escapes": escaped,
            "escape_rate": escaped / trials * 100,
            "average_steps": average("steps"),
            "average_encounters": average("encounters"),
            "average_john_health": average("john_health"),
            "average_failed_movements": average("failed_movements"),
            "average_path_length": average("john_path_length"),
            "average_intervention_time": recorded_average("intervention_time"),
            "average_detection_time": recorded_average("detection_time")
        }

        prefix = "improved" if improved else "basic"

        with open(prefix + "_results.csv", "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=results[0].keys())
            writer.writeheader()
            writer.writerows(results)

        with open(prefix + "_summary.json", "w") as f:
            json.dump(summary, f, indent=4)

        return summary

    @staticmethod
    def compare():
        basic = ExperimentRunner.run(30, False)
        improved = ExperimentRunner.run(30, True)

        with open("comparison_results.json", "w") as f:
            json.dump({"basic": basic, "improved": improved}, f, indent=4)

        return basic, improved


# TKINTER GUI
class TerminatorGUI:
    def __init__(self, root):
        self.root = root
        self.sim = Simulation()
        self.running = False
        self.size = 35

        root.title("Terminator 2 AI Simulation")
        root.configure(bg="#17232b")

        self.canvas = tk.Canvas(
            root, width=700, height=700, bg="#263640")
        self.canvas.pack(pady=10)

        controls = tk.Frame(root, bg="#17232b")
        controls.pack()

        for label, command in [
            ("START", self.start),
            ("PAUSE", self.pause),
            ("RESET", self.reset),
            ("EXPERIMENTS", self.experiments)
        ]:
            tk.Button(
                controls, text=label, command=command, width=12
            ).pack(side="left", padx=5)

        self.info = tk.Label(
            root, fg="white", bg="#17232b",
            font=("Arial", 10), justify="left")
        self.info.pack(pady=10)

        self.draw()

    def draw(self):
        self.canvas.delete("all")
        env = self.sim.environment
        size = self.size

        for x in range(20):
            for y in range(20):
                p = (x, y)
                colour = (
                    "#27ae60" if p == env.exit
                    else "#111820" if p in env.obstacles
                    else "#344954"
                )
                self.canvas.create_rectangle(
                    x*size, y*size, (x+1)*size, (y+1)*size,
                    fill=colour, outline="#40545e")

        self.canvas.create_text(
            19*size+17, 10*size+17,
            text="EXIT", fill="white")

        for agent, colour, label in [
            (self.sim.john, "#42d392", "J"),
            (self.sim.t800, "#3498db", "T8"),
            (self.sim.t1000, "#e74c3c", "T10")
        ]:
            x, y = agent.position
            self.canvas.create_oval(
                x*size+4, y*size+4, x*size+30, y*size+30,
                fill=colour, outline="white")
            self.canvas.create_text(
                x*size+17, y*size+17,
                text=label, fill="white")

        s = self.sim
        self.info.config(text=(
            f"Step: {s.steps} | Result: {s.result} | {s.stage}\n"
            f"John: {s.john.health} HP | Energy: {s.john.energy} | {s.john.objective}\n"
            f"T-800: {s.t800.health} HP | Energy: {s.t800.energy} | {s.t800.objective}\n"
            f"T-1000: {s.t1000.health} HP | Energy: {s.t1000.energy} | {s.t1000.objective}\n"
            f"Damage: {s.t1000.damage} | Encounters: {s.encounters}"
        ))

    def start(self):
        if not self.running and not self.sim.finished:
            self.running = True
            self.update()

    def pause(self):
        self.running = False

    def reset(self):
        self.pause()
        self.sim = Simulation()
        self.draw()

    def update(self):
        if self.running:
            self.sim.step()
            self.draw()

            if self.sim.finished:
                self.running = False
                messagebox.showinfo("Finished", self.sim.result)
            else:
                self.root.after(300, self.update)

    def experiments(self):
        self.pause()
        try:
            basic, improved = ExperimentRunner.compare()
            messagebox.showinfo(
                "Results",
                f"30 TRIALS PER VERSION\n\n"
                f"BASIC AI\n"
                f"Escapes: {basic['successful_escapes']}\n"
                f"Escape rate: {basic['escape_rate']:.2f}%\n"
                f"Average steps: {basic['average_steps']:.2f}\n"
                f"Failed movements: {basic['average_failed_movements']:.2f}\n\n"
                f"IMPROVED AI\n"
                f"Escapes: {improved['successful_escapes']}\n"
                f"Escape rate: {improved['escape_rate']:.2f}%\n"
                f"Average steps: {improved['average_steps']:.2f}\n"
                f"Failed movements: {improved['average_failed_movements']:.2f}"
            )
        except Exception as e:
            messagebox.showerror("Error", str(e))


# MAIN
if __name__ == "__main__":
    root = tk.Tk()
    app = TerminatorGUI(root)
    root.mainloop()
