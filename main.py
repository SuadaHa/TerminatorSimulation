
import tkinter as tk
from tkinter import messagebox
import random, csv, json, heapq


# ENVIRONMENT
class Environment:
    def __init__(self, seed=42):
        r = random.Random(seed)
        self.width, self.height = 25, 20
        self.exit = (24, 10)
        self.obstacles = {
            (x, y) for x in range(25) for y in range(20)
            if r.random() < 0.19
        }

        path = ([(x, 14) for x in range(12, 21)] +
                [(20, y) for y in range(10, 15)] +
                [(x, 10) for x in range(20, 25)])

        for p in path + [(12, 14), (10, 14), (12, 2), self.exit]:
            self.obstacles.discard(p)

    def valid(self, p):
        return (0 <= p[0] < self.width and
                0 <= p[1] < self.height and
                p not in self.obstacles)

    def neighbours(self, p):
        x, y = p
        return [q for q in [(x+1,y),(x-1,y),(x,y+1),(x,y-1)]
                if self.valid(q)]

    def update(self):
        self.obstacles.discard(self.exit)


# AGENTS
class Agent:
    def __init__(self, pos, health, energy=150):
        self.position = pos
        self.health = health
        self.energy = energy
        self.damage = 0
        self.memory = {}
        self.objective = "Starting"


# SIMULATION
class Simulation:
    def __init__(self, seed=42):
        random.seed(seed)
        self.environment = Environment(seed)
        self.john = Agent((12,14), 100)
        self.t800 = Agent((10,14), 150, 180)
        self.t1000 = Agent((12,2), 120, 200)
        self.steps = self.encounters = 0
        self.finished, self.result = False, "RUNNING"
        self.stage = "Ready"

    def distance(self, a, b):
        return abs(a[0]-b[0]) + abs(a[1]-b[1])

    # 1. PERCEPTION
    def perceive(self, agent):
        return {
            "john": self.john.position,
            "guardian": self.t800.position,
            "enemy": self.t1000.position,
            "exit": self.environment.exit,
            "obstacles": self.environment.obstacles,
            "health": agent.health,
            "energy": agent.energy
        }

    # 2. INTERNAL STATE
    def update_memory(self, agent, view):
        agent.memory.update(view)
        agent.memory["last_position"] = agent.position

    # 3. PATHFINDING AND EVALUATION
    def decide(self, agent, target, avoid=()):
        start = agent.position
        queue = [(0, start)]
        paths = {start: None}
        costs = {start: 0}

        while queue:
            _, p = heapq.heappop(queue)

            if p == target:
                break

            for n in self.environment.neighbours(p):
                danger = 12 if n in avoid else 0
                cost = costs[p] + 1 + danger

                if cost < costs.get(n, float("inf")):
                    costs[n] = cost
                    paths[n] = p
                    h = self.distance(n, target)
                    heapq.heappush(queue, (cost+h, n))

        if target not in paths:
            return start

        p = target
        while paths[p] != start and paths[p] is not None:
            p = paths[p]

        return p

    # 4. SELECT ACTIONS
    def select_actions(self, views):
        john = self.john.position
        enemy = self.t1000.position
        guardian = self.t800.position
        danger = self.distance(john, enemy)

        self.john.objective = (
            "Evading" if danger <= 5 else "Escaping"
        )

        self.t800.objective = "Protecting John"

        self.t1000.objective = (
            "Finding alternative route" if danger <= 5
            else "Hunting John"
        )

        # John avoids the enemy
        john_move = self.decide(
            self.john, self.environment.exit, [enemy]
        )

        # T800 moves to a defensive position near John
        guards = self.environment.neighbours(john)
        guard = min(
            guards,
            key=lambda p: self.distance(p, enemy),
            default=john
        )

        t800_move = self.decide(self.t800, guard)

        # T1000 tries to approach John while avoiding T800
        blocked = [guardian] + self.environment.neighbours(guardian)

        t1000_move = self.decide(
            self.t1000, john, blocked
        )

        return {
            self.john: john_move,
            self.t800: t800_move,
            self.t1000: t1000_move
        }

    # 5. EXECUTE ACTIONS
    def act(self, agent, destination):
        if destination != agent.position and agent.energy > 0:
            agent.position = destination
            agent.energy -= 1

    # 6. ENVIRONMENT UPDATE
    def update_environment(self):
        self.environment.update()

    # 7. CONSEQUENCES AND COMBAT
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

                # Guardian pushes enemy away
                self.t1000.position = (12, 2)
                self.t800.objective = "Intercepting enemy"
            else:
                self.john.health -= 25

        if self.t800.health <= 0:
            self.t800.objective = "Disabled"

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

        for a in [self.john, self.t800, self.t1000]:
            a.memory["last_seen_john"] = self.john.position
            a.memory["last_seen_enemy"] = self.t1000.position

        if self.john.health < 40:
            self.john.objective = "Critical survival"

        if self.t800.health < 40:
            self.t800.objective = "Critically damaged"

        if self.t1000.health < 40:
            self.t1000.objective = "Damaged - adapting"

    # 9. NEXT DECISION
    def step(self):
        if self.finished:
            return

        agents = [self.john, self.t800, self.t1000]

        self.stage = "1. Perception"
        views = {a: self.perceive(a) for a in agents}

        self.stage = "2. Internal state"
        for a, v in views.items():
            self.update_memory(a, v)

        self.stage = "3-4. Evaluate and select"
        actions = self.select_actions(views)

        self.stage = "5. Action"
        for a in agents:
            self.act(a, actions[a])

        self.stage = "6. Environment update"
        self.update_environment()

        self.stage = "7. Consequences"
        self.consequences()

        self.stage = "8. Adaptation"
        self.adapt()

        self.steps += 1

        if self.steps >= 250 and not self.finished:
            self.finish("TIME LIMIT")

        self.stage = "9. Next decision"

    def finish(self, result):
        self.finished = True
        self.result = result


# EXPERIMENTS
class ExperimentRunner:
    @staticmethod
    def run(trials=30):
        results = []

        for seed in range(trials):
            s = Simulation(seed)

            while not s.finished:
                s.step()

            results.append({
                "seed": seed,
                "result": s.result,
                "steps": s.steps,
                "encounters": s.encounters,
                "john_health": s.john.health,
                "t800_health": s.t800.health,
                "t1000_health": s.t1000.health,
                "escape": s.result == "JOHN ESCAPED"
            })

        with open("experiment_results.csv", "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=results[0].keys())
            w.writeheader()
            w.writerows(results)

        escaped = sum(r["escape"] for r in results)

        summary = {
            "total_trials": trials,
            "successful_escapes": escaped,
            "escape_rate": escaped/trials,
            "average_steps": sum(r["steps"] for r in results)/trials,
            "average_encounters": sum(r["encounters"] for r in results)/trials
        }

        with open("experiment_summary.json", "w") as f:
            json.dump(summary, f, indent=4)

        return summary


# GUI
class TerminatorGUI:
    def __init__(self, root):
        self.root = root
        self.sim = Simulation()
        self.running = False

        root.title("Terminator 2 AI Simulation")
        root.configure(bg="#17232b")

        self.canvas = tk.Canvas(
            root, width=875, height=700, bg="#263640"
        )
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
                controls, text=label, command=command
            ).pack(side="left", padx=5)

        self.info = tk.Label(
            root, fg="white", bg="#17232b", font=("Arial", 10)
        )
        self.info.pack(pady=10)

        self.draw()

    def draw(self):
        self.canvas.delete("all")
        env, size = self.sim.environment, 35

        for x in range(25):
            for y in range(20):
                p = (x, y)
                colour = (
                    "#27ae60" if p == env.exit else
                    "#111820" if p in env.obstacles else
                    "#344954"
                )

                self.canvas.create_rectangle(
                    x*size, y*size,
                    (x+1)*size, (y+1)*size,
                    fill=colour, outline="#40545e"
                )

        self.canvas.create_text(
            24*size+17, 10*size+17,
            text="EXIT", fill="white"
        )

        for a, colour, label in [
            (self.sim.john, "#42d392", "J"),
            (self.sim.t800, "#3498db", "T8"),
            (self.sim.t1000, "#e74c3c", "T10")
        ]:
            x, y = a.position

            self.canvas.create_oval(
                x*size+4, y*size+4,
                x*size+31, y*size+31,
                fill=colour, outline="white"
            )

            self.canvas.create_text(
                x*size+17, y*size+17,
                text=label, fill="white"
            )

        s = self.sim
        self.info.config(text=(
            f"Step: {s.steps} | Result: {s.result} | Stage: {s.stage}\n"
            f"John: {s.john.health} HP | Energy: {s.john.energy} | {s.john.objective}\n"
            f"T800: {s.t800.health} HP | Energy: {s.t800.energy} | {s.t800.objective}\n"
            f"T1000: {s.t1000.health} HP | Energy: {s.t1000.energy} | {s.t1000.objective}\n"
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
            s = ExperimentRunner.run(30)
            messagebox.showinfo(
                "Results",
                f"Trials: {s['total_trials']}\n"
                f"Escapes: {s['successful_escapes']}\n"
                f"Escape rate: {s['escape_rate']:.2%}\n"
                f"Average steps: {s['average_steps']:.2f}\n"
                f"Average encounters: {s['average_encounters']:.2f}"
            )
        except Exception as e:
            messagebox.showerror("Error", str(e))


# MAIN
if __name__ == "__main__":
    print("PROGRAM STARTING")
    root = tk.Tk()
    print("TKINTER STARTED")
    app = TerminatorGUI(root)
    root.mainloop()
