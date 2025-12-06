import pygame
import sys
import math
from pygame.math import Vector2

#  CONFIGURATION CONSTANTS

WIDTH, HEIGHT = 960, 540
FPS = 60

PLAYER_SPEED = 250        
PLAYER_RADIUS = 18
PLAYER_MAX_HEALTH = 100

CHASER_SPEED = 180         
CHASER_DAMAGE = 10
CHASER_COOLDOWN = 0.75     

PATROLLER_SPEED = 150     
PATROLLER_CHASE_SPEED = 210
PATROLLER_DAMAGE = 8
PATROLLER_COOLDOWN = 1.0
PATROLLER_DETECTION_RADIUS = 220   
PATROLLER_LOST_RADIUS = 260      

# Colors (R, G, B)
BLACK = (0, 0, 0)
WHITE = (230, 230, 230)
PLAYER_COLOR = (50, 200, 50)
CHASER_COLOR = (220, 50, 50)
PATROLLER_COLOR = (50, 120, 220)
HP_BAR_BG = (80, 80, 80)
HP_BAR_FG = (0, 200, 0)
TEXT_COLOR = (240, 240, 240)


# ---------------------- UTILITY FUNCTIONS --------------------------- #

def clamp(value, min_value, max_value):
    return max(min_value, min(value, max_value))


def circle_collision(pos_a: Vector2, radius_a: float,
                     pos_b: Vector2, radius_b: float) -> bool:
    return pos_a.distance_to(pos_b) <= (radius_a + radius_b)


# ---------------------- PLAYER CLASS --------------------------- #

class Player:
    def __init__(self, x: float, y: float):
        self.pos = Vector2(x, y)
        self.radius = PLAYER_RADIUS
        self.speed = PLAYER_SPEED
        self.health = PLAYER_MAX_HEALTH
        self.max_health = PLAYER_MAX_HEALTH

    def handle_input(self, dt: float):
        keys = pygame.key.get_pressed()
        move_dir = Vector2(0, 0)

        # WASD and arrow keys support
        if keys[pygame.K_w] or keys[pygame.K_UP]:
            move_dir.y -= 1
        if keys[pygame.K_s] or keys[pygame.K_DOWN]:
            move_dir.y += 1
        if keys[pygame.K_a] or keys[pygame.K_LEFT]:
            move_dir.x -= 1
        if keys[pygame.K_d] or keys[pygame.K_RIGHT]:
            move_dir.x += 1

        if move_dir.length_squared() > 0:
            move_dir = move_dir.normalize()

        self.pos += move_dir * self.speed * dt

        # Keep player inside window bounds
        self.pos.x = clamp(self.pos.x, self.radius, WIDTH - self.radius)
        self.pos.y = clamp(self.pos.y, self.radius, HEIGHT - self.radius)

    def take_damage(self, amount: float):
        self.health -= amount
        self.health = clamp(self.health, 0, self.max_health)

    def is_alive(self) -> bool:
        return self.health > 0

    def draw(self, surface: pygame.Surface):
        pygame.draw.circle(surface, PLAYER_COLOR, self.pos, self.radius)

    def draw_health_bar(self, surface: pygame.Surface):
        bar_width = 200
        bar_height = 18
        x = 20
        y = 20

        pygame.draw.rect(surface, HP_BAR_BG, (x, y, bar_width, bar_height))

        health_ratio = self.health / self.max_health
        fg_width = bar_width * health_ratio
        pygame.draw.rect(surface, HP_BAR_FG, (x, y, fg_width, bar_height))

        font = pygame.font.SysFont("consolas", 18)
        text = font.render(f"HP: {int(self.health)} / {self.max_health}", True, TEXT_COLOR)
        surface.blit(text, (x + 5, y - 20))


# ---------------------- ENEMY BASE CLASS --------------------------- #

class EnemyBase:

    def __init__(self, x: float, y: float, radius: float,
                 damage: float, cooldown: float):
        self.pos = Vector2(x, y)
        self.radius = radius
        self.damage = damage
        self.cooldown = cooldown
        self.time_since_last_hit = 0.0

    def update(self, dt: float, player: Player):
        raise NotImplementedError

    def try_damage_player(self, dt: float, player: Player):
        self.time_since_last_hit += dt
        if self.time_since_last_hit >= self.cooldown:
            if circle_collision(self.pos, self.radius, player.pos, player.radius):
                player.take_damage(self.damage)
                self.time_since_last_hit = 0.0

    def draw(self, surface: pygame.Surface):
        raise NotImplementedError


# ---------------------- AI TYPE 1: CHASER ENEMY --------------------------- #

class ChaserEnemy(EnemyBase):

    def __init__(self, x: float, y: float):
        super().__init__(x, y, radius=16, damage=CHASER_DAMAGE,
                         cooldown=CHASER_COOLDOWN)
        self.speed = CHASER_SPEED

    def update(self, dt: float, player: Player):
        # Direction vector from enemy to player
        direction = player.pos - self.pos
        if direction.length_squared() > 0:
            direction = direction.normalize()
            self.pos += direction * self.speed * dt

        # Damage check
        self.try_damage_player(dt, player)

    def draw(self, surface: pygame.Surface):
        pygame.draw.circle(surface, CHASER_COLOR, self.pos, self.radius)


# ---------------------- AI TYPE 2: PATROLLER WITH FSM --------------------------- #

class PatrollerEnemy(EnemyBase):

    def __init__(self, waypoints, start_index=0):
        # Initialize at first waypoint
        start_pos = Vector2(waypoints[start_index])
        super().__init__(start_pos.x, start_pos.y, radius=16,
                         damage=PATROLLER_DAMAGE,
                         cooldown=PATROLLER_COOLDOWN)

        self.waypoints = [Vector2(p) for p in waypoints]
        self.current_index = start_index

        self.state = "PATROL"
        self.speed = PATROLLER_SPEED
        self.chase_speed = PATROLLER_CHASE_SPEED

        self.epsilon = 5.0  # distance threshold to consider "arrived"

    def _move_towards(self, target: Vector2, speed: float, dt: float):
        direction = target - self.pos
        if direction.length_squared() > 0:
            direction = direction.normalize()
            self.pos += direction * speed * dt

    def _get_closest_waypoint_index(self) -> int:
        min_dist = float("inf")
        closest_idx = 0
        for i, wp in enumerate(self.waypoints):
            d = self.pos.distance_to(wp)
            if d < min_dist:
                min_dist = d
                closest_idx = i
        return closest_idx

    def update(self, dt: float, player: Player):
        player_dist = self.pos.distance_to(player.pos)

        # ---- State Transitions ---- #
        if self.state == "PATROL":
            if player_dist <= PATROLLER_DETECTION_RADIUS:
                self.state = "CHASE"

        elif self.state == "CHASE":
            if player_dist > PATROLLER_LOST_RADIUS:
                # Lost sight of player, switch to RETURN
                self.state = "RETURN"
                self.current_index = self._get_closest_waypoint_index()

        elif self.state == "RETURN":
            # When we reached the current waypoint, go back to PATROL
            current_wp = self.waypoints[self.current_index]
            if self.pos.distance_to(current_wp) <= self.epsilon:
                self.state = "PATROL"

        # ---- State Behaviours ---- #
        if self.state == "PATROL":
            target_wp = self.waypoints[self.current_index]
            self._move_towards(target_wp, self.speed, dt)

            # Switch to next waypoint if close enough
            if self.pos.distance_to(target_wp) <= self.epsilon:
                self.current_index = (self.current_index + 1) % len(self.waypoints)

        elif self.state == "CHASE":
            self._move_towards(player.pos, self.chase_speed, dt)

        elif self.state == "RETURN":
            target_wp = self.waypoints[self.current_index]
            self._move_towards(target_wp, self.speed, dt)

        # Damage check
        self.try_damage_player(dt, player)

    def draw(self, surface: pygame.Surface):
        pygame.draw.circle(surface, PATROLLER_COLOR, self.pos, self.radius)

        # OPTIONAL: draw debug lines for waypoints and state
        # Comment out in final build if you don't want to show them.
        for wp in self.waypoints:
            pygame.draw.circle(surface, (120, 120, 255), wp, 4, 1)

        # Draw tiny text above this enemy showing its current state
        font = pygame.font.SysFont("consolas", 14)
        text = font.render(self.state, True, WHITE)
        surface.blit(text, (self.pos.x - 25, self.pos.y - 30))


# ---------------------- MAIN GAME CLASS --------------------------- #

class Game:
    def __init__(self):
        pygame.init()
        pygame.display.set_caption("304CR – Games and AI CW2 Demo")
        self.screen = pygame.display.set_mode((WIDTH, HEIGHT))
        self.clock = pygame.time.Clock()

        self.player = Player(WIDTH / 2, HEIGHT / 2)

        # Spawn some chasers
        self.enemies = [
            ChaserEnemy(100, 100),
            ChaserEnemy(WIDTH - 120, 120),
        ]

        # Spawn a patroller with waypoints (rectangle-shaped patrol path)
        patrol_waypoints = [
            (200, 400),
            (760, 400),
            (760, 280),
            (200, 280),
        ]
        self.enemies.append(PatrollerEnemy(patrol_waypoints, start_index=0))

        self.font = pygame.font.SysFont("consolas", 18)
        self.running = True

    def run(self):
        while self.running:
            dt = self.clock.tick(FPS) / 1000.0  # seconds per frame

            self.handle_events()
            self.update(dt)
            self.draw()

        pygame.quit()
        sys.exit()

    def handle_events(self):
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.running = False

            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    self.running = False

    def update(self, dt: float):
        if not self.player.is_alive():
            return  # freeze game when player is dead

        self.player.handle_input(dt)

        for enemy in self.enemies:
            enemy.update(dt, self.player)

    def draw(self):
        self.screen.fill(BLACK)

        # Draw player and enemies
        self.player.draw(self.screen)
        for enemy in self.enemies:
            enemy.draw(self.screen)

        # UI overlays
        self.player.draw_health_bar(self.screen)
        self.draw_info_text()

        pygame.display.flip()

    def draw_info_text(self):
        lines = [
            "304CR Games and AI – CW2 Demo",
            "Move: WASD / Arrow Keys | Quit: ESC",
            "AI 1 (Red): Chaser – simple pursuit behaviour",
            "AI 2 (Blue): Patroller – FSM with PATROL/CHASE/RETURN",
        ]
        for i, line in enumerate(lines):
            text_surf = self.font.render(line, True, TEXT_COLOR)
            self.screen.blit(text_surf, (20, HEIGHT - 100 + i * 20))


# ---------------------- ENTRY POINT --------------------------- #

if __name__ == "__main__":
    Game().run()
