import time
import cv2
import numpy as np
from detector import BlinkDetector
from game import Game
import pygame
import sys
import json
import os

WIDTH = 1500
HEIGHT = 925
CAM_W = 600
CAM_H = 500
GAME_W = WIDTH - CAM_W
GAME_H = HEIGHT
CONFIG_PATH = os.path.join(os.path.dirname(__file__), "config.json")
ASSETS_DIR = os.path.join(os.path.dirname(__file__), "assets")
DISPLAY_IMG_NAME = "display.png"

def cv2frame_to_surface(frame):
    arr = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    arr = np.rot90(arr)
    surf = pygame.surfarray.make_surface(arr)
    surf = pygame.transform.scale(surf, (CAM_W, CAM_H))
    return surf

def draw_text_on_surface(surf, text, x, y, size=20, color=(255,255,255)):
    font = pygame.font.SysFont('Arial', size)
    r = font.render(text, True, color)
    surf.blit(r, (x,y))

def save_config(cfg):
    with open(CONFIG_PATH, "w") as f:
        json.dump(cfg, f, indent=2)

def load_config():
    if os.path.exists(CONFIG_PATH):
        with open(CONFIG_PATH, "r") as f:
            return json.load(f)
    return {}

def remap_winks(event_list):
    mapped = []
    for e in event_list:
        if e == "wink_left":
            mapped.append("wink_right")
        elif e == "wink_right":
            mapped.append("wink_left")
        else:
            mapped.append(e)
    return mapped

def load_display_image():
    path = os.path.join(ASSETS_DIR, DISPLAY_IMG_NAME)
    if os.path.exists(path):
        try:
            img = pygame.image.load(path).convert_alpha()
            return img
        except Exception:
            return None
    return None

def main():
    pygame.init()
    screen = pygame.display.set_mode((WIDTH, HEIGHT))
    pygame.display.set_caption("Blink, Hand & Emotion Gesture Game") # Updated caption
    clock = pygame.time.Clock()
    
    cap = cv2.VideoCapture(0)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, CAM_W)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, CAM_H)
    
    detector = BlinkDetector()
    cfg = load_config()
    if "closed_thresh" in cfg:
        detector.closed_thresh = cfg.get("closed_thresh", detector.closed_thresh)
    if "dbl_interval" in cfg:
        detector.dbl_interval = cfg.get("dbl_interval", detector.dbl_interval)

    # load display image once (will be rescaled dynamically)
    display_img_raw = load_display_image()

    game = Game(GAME_W, GAME_H)
    paused = False

    calib_mode = False
    recording_open = False
    recording_closed = False
    open_samples = []
    closed_samples = []
    RECORD_FRAMES = 60
    frames_count = 0

    title_font = pygame.font.SysFont('Arial', 22)
    small_font = pygame.font.SysFont('Arial', 16)

    while True:
        ret, frame = cap.read()
        if not ret:
            print("Failed to grab frame from camera.")
            break

        # --- ADDED: Flip the frame horizontally for a mirror effect ---
        frame = cv2.flip(frame, 1)

        events, vis = detector.process(frame)
        vis_display = vis

        # --- Handle gesture logic loop ---
        for e in events:
            if calib_mode:
                pass # Ignore all gestures in calibration

            elif e == "blink_double":
                if paused:
                    # If paused, double blink means RESUME
                    paused = False
                else:
                    # If not paused, double blink means PAUSE
                    paused = True
                    # When pausing, update the emotion display to current stable emotion
                    game.set_pause_emotion_display(detector.emotion_state)
            
            elif e == "fist":
                if paused or game.over:
                    # If paused or game over, fist means RESTART
                    game.reset()
                    paused = False
            
            # --- MODIFIED: Handle emotion events via Open Hand ---
            elif e == "open_hand" and paused:
                # Only trigger on open hand *while* paused
                current_emotion = detector.emotion_state
                game.set_background(current_emotion)
                game.set_pause_emotion_display(current_emotion)
            # --- End Emotion ---

            # --- Game-only gestures (ignored if paused/calib/etc) ---
            if not paused and not game.over and not calib_mode:
                if e == "blink_single":
                    game.shoot()
                
                elif "select_lane_" in e:
                    try:
                        lane_str = e.split('_')[-1]
                        lane_id = int(lane_str)
                        game.player.set_lane(lane_id)
                    except Exception:
                        pass # Ignore malformed event
        # --- END MODIFICATION ---


        # --- Handle keyboard events ---
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                cap.release()
                pygame.quit()
                sys.exit()
            if ev.type == pygame.KEYDOWN:
                if ev.key == pygame.K_LEFT:
                    game.player.move_left()
                if ev.key == pygame.K_RIGHT:
                    game.player.move_right()
                if ev.key == pygame.K_UP:
                    game.shoot()
                if ev.key == pygame.K_ESCAPE:
                    paused = not paused
                if ev.key == pygame.K_r:
                    game.reset()
                    paused = False
                if ev.key == pygame.K_c:
                    calib_mode = not calib_mode
                    recording_open = recording_closed = False
                    open_samples = []
                    closed_samples = []
                    frames_count = 0
                if calib_mode and ev.key == pygame.K_o:
                    recording_open = True
                    open_samples = []
                    frames_count = 0
                if calib_mode and ev.key == pygame.K_x:
                    recording_closed = True
                    closed_samples = []
                    frames_count = 0
                if calib_mode and ev.key == pygame.K_s:
                    if open_samples and closed_samples:
                        avg_open = sum(open_samples)/len(open_samples)
                        avg_closed = sum(closed_samples)/len(closed_samples)
                        threshold = (avg_open + avg_closed)/2.0
                        detector.closed_thresh = threshold
                        cfg2 = {"closed_thresh": detector.closed_thresh, "dbl_interval": detector.dbl_interval}
                        save_config(cfg2)
                        calib_mode = False
                if calib_mode and ev.key == pygame.K_q:
                    calib_mode = False

        # Calibration frame sampling
        if calib_mode:
            if recording_open:
                if detector.last_ear is not None:
                    open_samples.append(detector.last_ear)
                frames_count += 1
                if frames_count >= RECORD_FRAMES:
                    recording_open = False
            if recording_closed:
                if detector.last_ear is not None:
                    closed_samples.append(detector.last_ear)
                frames_count += 1
                if frames_count >= RECORD_FRAMES:
                    recording_closed = False

        if not paused and not calib_mode:
            dt = clock.get_time() / 1000.0
            game.update(dt)

        screen.fill((30,30,30))

        # Camera surface (left top)
        # invert camera
        vis_display = cv2.flip(vis_display, 1)
        cam_surf = cv2frame_to_surface(vis_display)

        # Control panel overlay on camera
        controls_bg_rect = pygame.Rect(5, 5, 330, 155)
        controls_surf = pygame.Surface(controls_bg_rect.size, pygame.SRCALPHA)
        pygame.draw.rect(
            controls_surf,
            (0, 0, 0, 120),
            controls_surf.get_rect(),
            border_radius=8
        )
        cam_surf.blit(controls_surf, controls_bg_rect.topleft)

        # Controls text
        draw_text_on_surface(cam_surf, "CONTROLS:", 10, 8, size=18, color=(255,255,255))
        draw_text_on_surface(cam_surf, "Index Finger - Move LANE", 10, 36, size=16)
        draw_text_on_surface(cam_surf, "Single blink - Shoot (UP)", 10, 60, size=16)
        draw_text_on_surface(cam_surf, "Double blink - Pause / Resume (ESC)", 10, 86, size=16)
        draw_text_on_surface(cam_surf, "Fist (Paused) - Restart (R)", 10, 112, size=16)
        draw_text_on_surface(cam_surf, "Keyboard Arrows - Move/Shoot", 10, 136, size=16)

        # Calibration overlay on camera
        if calib_mode:
            overlay = pygame.Surface((CAM_W, CAM_H), pygame.SRCALPHA)
            overlay.fill((0,0,0,120))
            cam_surf.blit(overlay, (0,0))
            draw_text_on_surface(cam_surf, "CALIBRATION MODE", 10, 160, size=20)
            draw_text_on_surface(cam_surf, "O: Record OPEN (2s)   X: Record CLOSED (2s)", 10, 190, size=16)
            draw_text_on_surface(cam_surf, "S: Save Threshold     Q: Cancel", 10, 220, size=16)
            if recording_open:
                draw_text_on_surface(cam_surf, f"Recording OPEN... {len(open_samples)}/{RECORD_FRAMES}", 10, 260, size=16, color=(0,255,0))
            if recording_closed:
                draw_text_on_surface(cam_surf, f"Recording CLOSED... {len(closed_samples)}/{RECORD_FRAMES}", 10, 290, size=16, color=(255,80,80))

        # blit camera panel to screen
        screen.blit(cam_surf, (0,0))

        # "Press C" hint just below camera (left column)
        draw_text_on_surface(screen, "Press C for Blink Calibration", 10, CAM_H - 22, size=14, color=(200,200,200))

        # ----------------------------
        # Display image panel (between camera and instruction)
        # ----------------------------
        
        # --- MODIFIED: Increased instruction panel height ---
        instr_panel_h = 160 # Was 140
        instr_panel_margin = 12
        
        instr_panel_w = CAM_W - 24
        instr_x = 12
        instr_y = HEIGHT - instr_panel_h - instr_panel_margin

        display_top = CAM_H + 12
        display_left = instr_x
        display_w = instr_panel_w
        display_h = max(40, instr_y - display_top - 12) 

        display_rect = pygame.Rect(display_left, display_top, display_w, display_h)
        display_surf = pygame.Surface((display_w, display_h))
        display_surf.fill((34,34,34)) 

        if display_img_raw is not None:
            try:
                scaled = pygame.transform.smoothscale(display_img_raw, (display_w, display_h))
                display_surf.blit(scaled, (0,0))
            except Exception:
                display_surf.blit(display_img_raw, (0,0))
        else:
            pygame.draw.rect(display_surf, (60,60,60), (4,4, display_w-8, display_h-8), border_radius=8)
            draw_text_on_surface(display_surf, "display.png not found in assets/", 12, 10, size=16, color=(200,200,200))
            draw_text_on_surface(display_surf, "Put your image at assets/display.png", 12, 36, size=14, color=(180,180,180))

        screen.blit(display_surf, (display_left, display_top))

        # ---------------------------
        # Instructions panel (bottom-left of the entire window)
        # ---------------------------
        # instr_panel_w, instr_x, instr_y, instr_panel_h defined above
        
        instr_surf = pygame.Surface((instr_panel_w, instr_panel_h), pygame.SRCALPHA)
        bg = pygame.Surface((instr_panel_w, instr_panel_h), pygame.SRCALPHA)
        pygame.draw.rect(bg, (40,40,40,220), (0,0,instr_panel_w, instr_panel_h), border_radius=10)
        instr_surf.blit(bg, (0,0))

        box_x = 12
        box_y = 10
        draw_text_on_surface(instr_surf, "GAME INSTRUCTIONS", box_x, box_y, size=18, color=(255,255,255))
        
        draw_text_on_surface(instr_surf, "- Single blink to SHOOT Skeletons (+5 on Kill)", box_x, box_y + 28, size=15)
        
        draw_text_on_surface(instr_surf, "- Collect Coins (+1)", box_x, box_y + 52, size=15)
        draw_text_on_surface(instr_surf, "- Avoid Bombs", box_x, box_y + 76, size=15)
        draw_text_on_surface(instr_surf, "- Point index finger to change lanes", box_x, box_y + 100, size=15)
        
        # --- ADDED: Emotion instruction ---
        draw_text_on_surface(instr_surf, "- Open Hand (in pause menu) to set emotion", box_x, box_y + 124, size=15)

        screen.blit(instr_surf, (instr_x, instr_y))

        # Draw game on right
        game_surf = pygame.Surface((GAME_W, GAME_H))
        game.draw(game_surf, paused)
        screen.blit(game_surf, (CAM_W,0))

        pygame.display.flip()
        clock.tick(30)

    cap.release()
    pygame.quit()

if __name__ == '__main__':
    main()

