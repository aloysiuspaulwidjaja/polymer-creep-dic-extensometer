import cv2
import numpy as np
import math
import sys

# --- CONFIGURATION ---
CAMERA_INDEX = 1 
KNOWN_MOVEMENT_MM = 10.00 # 5 revolutions of a 2mm pitch leadscrew

print("\n=====================================")
print("  KINEMATIC DIC OPTICAL CALIBRATOR")
print("=====================================\n")

# --- 1. LOAD OPTICS ---
try:
    calib_data = np.load('calibration_data.npz')
    mtx, dist = calib_data['mtx'], calib_data['dist']
    print("-> OPTICS: 'calibration_data.npz' loaded.")
except IOError:
    print("-> ERROR: 'calibration_data.npz' missing! Cannot calibrate.")
    sys.exit()

cap = cv2.VideoCapture(CAMERA_INDEX, cv2.CAP_DSHOW)
cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*'MJPG'))
cap.set(cv2.CAP_PROP_FRAME_WIDTH, 4608)
cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 2592)

ret, test_frame = cap.read()
if not ret: sys.exit("Failed to grab camera.")
    
raw_h, raw_w = test_frame.shape[:2]
newcameramtx, roi = cv2.getOptimalNewCameraMatrix(mtx, dist, (raw_w, raw_h), 0, (raw_w, raw_h))
crop_x, crop_y, crop_w, crop_h = roi

# --- STATE VARIABLES ---
thresh_val, min_area, max_area = 75, 1000, 2000
min_circ, max_circ = 0.3, 1.1
baseline_distance_px = None

print("\n--- CONTROLS ---")
print("Press 't' | 'a'/'s' | 'c'/'v' to tune optics.")
print("Press 'z' to ZERO the baseline distance.")
print("Press 'k' to CALCULATE the scale factor after the 10mm drop.")
print("Press 'q' to quit.")
print("------------------\n")

while True:
    ret, frame = cap.read()
    if not ret: break

    undistorted_frame = cv2.undistort(frame, mtx, dist, None, newcameramtx)
    undistorted_frame = undistorted_frame[crop_y:crop_y+crop_h, crop_x:crop_x+crop_w]

    h, w = undistorted_frame.shape[:2]
    gray = cv2.cvtColor(undistorted_frame, cv2.COLOR_BGR2GRAY)
    _, thresh = cv2.threshold(gray, thresh_val, 255, cv2.THRESH_BINARY_INV)
    contours, _ = cv2.findContours(thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    debug_frame = undistorted_frame.copy()
    
    valid_centroids = []
    v_count, f_count = 1, 1

    # --- TUNING HUD & FILTERING ---
    for c in contours:
        area = cv2.contourArea(c)
        if area > 50: 
            perimeter = cv2.arcLength(c, True)
            if perimeter > 0:
                circularity = 4 * np.pi * (area / (perimeter * perimeter))
                x, y, w_box, h_box = cv2.boundingRect(c)

                if min_area < area < max_area and min_circ < circularity < max_circ:
                    cv2.drawContours(debug_frame, [c], -1, (0, 255, 0), 3)
                    cv2.putText(debug_frame, f"V{v_count}", (x, y - 20), cv2.FONT_HERSHEY_SIMPLEX, 2, (0, 255, 0), 4)
                    hud_text = f"V{v_count} - A: {int(area)} | C: {circularity:.2f}"
                    cv2.putText(debug_frame, hud_text, (w - 1100, 150 + (v_count * 100)), cv2.FONT_HERSHEY_SIMPLEX, 2.5, (0, 255, 0), 5)
                    v_count += 1
                    
                    M = cv2.moments(c)
                    if M["m00"] != 0:
                        valid_centroids.append((M["m10"] / M["m00"], M["m01"] / M["m00"]))
                else:
                    if area > 200:
                        cv2.drawContours(debug_frame, [c], -1, (0, 0, 255), 3)
                        if f_count <= 10:
                            hud_text = f"F{f_count} - A: {int(area)} | C: {circularity:.2f}"
                            cv2.putText(debug_frame, hud_text, (w - 1100, 1100 + (f_count * 100)), cv2.FONT_HERSHEY_SIMPLEX, 2.5, (0, 0, 255), 5)
                        f_count += 1

    # --- KINEMATIC MATH LOGIC ---
    if len(valid_centroids) == 2:
        # Sub-pixel interpolation
        rough_centers = np.array(valid_centroids, dtype=np.float32).reshape(-1, 1, 2)
        criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 100, 0.001)
        refined_centers = cv2.cornerSubPix(gray, rough_centers, (5, 5), (-1, -1), criteria)
        
        # Sort top-to-bottom so dot 1 is always the top dot
        pts = sorted([tuple(pt[0]) for pt in refined_centers], key=lambda p: p[1])
        pt1, pt2 = pts[0], pts[1]

        cv2.line(debug_frame, (int(pt1[0]), int(pt1[1])), (int(pt2[0]), int(pt2[1])), (255, 0, 255), 4)
        current_distance_px = math.sqrt((pt2[0] - pt1[0])**2 + (pt2[1] - pt1[1])**2)

        if baseline_distance_px is None:
            cv2.putText(debug_frame, "2 DOTS LOCKED: Press 'z' to ZERO", (50, 100), cv2.FONT_HERSHEY_SIMPLEX, 2, (0, 0, 255), 4)
        else:
            delta_px = abs(current_distance_px - baseline_distance_px)
            cv2.putText(debug_frame, f"Pixels Moved: {delta_px:.2f} px", (50, 100), cv2.FONT_HERSHEY_SIMPLEX, 2, (0, 255, 255), 4)
            cv2.putText(debug_frame, "TRIGGER ESP32 DROP, THEN PRESS 'k'", (50, 180), cv2.FONT_HERSHEY_SIMPLEX, 1.5, (0, 255, 255), 4)

    else:
        cv2.putText(debug_frame, f"Looking for 2 dots... Found {len(valid_centroids)}", (50, 100), cv2.FONT_HERSHEY_SIMPLEX, 2, (0, 0, 255), 4)

    # --- 1:1 TRUE PIXEL CROPS ---
    crop_size = 700
    center_y, center_x = h // 2, w // 2
    y1, y2 = center_y - crop_size//2, center_y + crop_size//2
    x1, x2 = center_x - crop_size//2, center_x + crop_size//2

    if y1 > 0 and x1 > 0 and y2 < h and x2 < w:
        raw_crop = undistorted_frame[y1:y2, x1:x2].copy()
        thresh_crop = thresh[y1:y2, x1:x2].copy()
        thresh_crop_color = cv2.cvtColor(thresh_crop, cv2.COLOR_GRAY2BGR)

        cv2.putText(raw_crop, "1:1 Raw Pixels", (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 255), 3)
        cv2.putText(thresh_crop_color, "1:1 Threshold Mask", (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 255), 3)
        
        dot_index = 1
        for cx, cy in valid_centroids:
            if x1 <= cx < x2 and y1 <= cy < y2:
                local_cx, local_cy = int(cx - x1), int(cy - y1)
                
                cv2.circle(raw_crop, (local_cx, local_cy), 4, (0, 255, 0), -1)
                cv2.circle(thresh_crop_color, (local_cx, local_cy), 4, (0, 255, 0), -1)
                
                cv2.putText(raw_crop, f"D{dot_index}", (local_cx + 10, local_cy - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 0), 2)
                cv2.putText(thresh_crop_color, f"D{dot_index}", (local_cx + 10, local_cy - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 0), 2)
                
                list_y = 60 + (dot_index * 30)
                coord_text = f"D{dot_index}: ({cx:.1f}, {cy:.1f})"
                cv2.putText(raw_crop, coord_text, (20, list_y), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
                cv2.putText(thresh_crop_color, coord_text, (20, list_y), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
                
                dot_index += 1

        cv2.imshow('1:1 Raw View', raw_crop)
        cv2.imshow('1:1 Mask View', thresh_crop_color)

    cv2.imshow('Kinematic Calibrator', cv2.resize(debug_frame, (1024, 576)))

    # --- THE CONSOLE INPUT LOGIC ---
    key = cv2.waitKey(1) & 0xFF
    if key == ord('q'): 
        break
    elif key == ord('z') and len(valid_centroids) == 2:
        baseline_distance_px = current_distance_px
        print(f"\n-> ZERO STATE LOCKED! Baseline: {baseline_distance_px:.2f} px")
    elif key == ord('k') and baseline_distance_px is not None:
        delta_px = abs(current_distance_px - baseline_distance_px)
        if delta_px > 0:
            scale_factor = KNOWN_MOVEMENT_MM / delta_px
            print("\n*** CALIBRATION LOCKED ***")
            print(f"Physical Movement: {KNOWN_MOVEMENT_MM:.2f} mm")
            print(f"Optical Movement:  {delta_px:.2f} pixels")
            print(f"-> SCALE FACTOR:   {scale_factor:.6f} mm/pixel")
            print("\nSAVE THIS NUMBER FOR YOUR MAIN APP!")
        else:
            print("Error: No pixel movement detected.")
    elif key == ord('t'):
        try: thresh_val = int(input(f"\nThresh is {thresh_val}. Enter new: "))
        except ValueError: pass
    elif key == ord('a'):
        try: min_area = int(input(f"\nMIN Area is {min_area}. Enter new: "))
        except ValueError: pass
    elif key == ord('s'):
        try: max_area = int(input(f"\nMAX Area is {max_area}. Enter new: "))
        except ValueError: pass
    elif key == ord('c'):
        try: min_circ = float(input(f"\nMIN Circ is {min_circ}. Enter new: "))
        except ValueError: pass
    elif key == ord('v'):
        try: max_circ = float(input(f"\nMAX Circ is {max_circ}. Enter new: "))
        except ValueError: pass

cap.release()
cv2.destroyAllWindows()