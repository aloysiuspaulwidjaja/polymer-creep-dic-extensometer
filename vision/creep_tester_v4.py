import cv2
import numpy as np
import os
import time
import csv
import sys
import serial
import threading
import gspread

# --- CONFIGURATION ---
CAMERA_INDEX = 1 
INITIAL_AREA_MM2 = 19.2  
PHYSICAL_GAUGE_LENGTH_MM = 25.0 

# --- HARDWARE & CLOUD CONFIGURATION ---
ESP_PORT = os.getenv('ESP_PORT', 'COM3')  # Update to your ESP32 serial port (e.g., COM3 or /dev/ttyUSB0)
BAUD_RATE = 115200
GOOGLE_SHEET_ID = os.getenv('GOOGLE_SHEET_ID', 'YOUR_GOOGLE_SHEET_ID_HERE')
GOOGLE_CREDENTIALS_PATH = os.getenv('GOOGLE_CREDENTIALS_PATH', 'credentials.json')

# --- GLOBAL VARIABLES ---
current_force = 0.0
serial_connected = False
cloud_queue = []  
system_running = True  

def google_sheets_worker():
    """Background thread that bulk-uploads data to Google Sheets every 10 seconds."""
    if not GOOGLE_SHEET_ID or GOOGLE_SHEET_ID == 'YOUR_GOOGLE_SHEET_ID_HERE' or not os.path.exists(GOOGLE_CREDENTIALS_PATH):
        print("-> CLOUD: Disabled (set GOOGLE_SHEET_ID and provide credentials.json to enable Google Sheets sync).")
        return

    try:
        gc = gspread.service_account(filename=GOOGLE_CREDENTIALS_PATH)
        sh = gc.open_by_key(GOOGLE_SHEET_ID)
        worksheet = sh.sheet1
        print("-> CLOUD SUCCESS: Connected to Google Sheets.")
    except Exception as e:
        print(f"-> CLOUD ERROR: Could not connect to Google Sheets. Check {GOOGLE_CREDENTIALS_PATH}.\n{e}")
        return

    while system_running or len(cloud_queue) > 0:
        time.sleep(10) 
        if len(cloud_queue) > 0:
            batch = cloud_queue.copy()
            cloud_queue.clear()
            try:
                worksheet.append_rows(batch)
                print(f"-> CLOUD: Uploaded {len(batch)} rows.")
            except Exception as e:
                print(f"-> CLOUD ERROR: Upload failed. Reason: {e}") 
                cloud_queue.extend(batch)
                
    print("-> CLOUD: Final sync complete. Worker shutting down.")

def read_serial_data(ser):
    """Background thread that constantly listens to the ESP32."""
    global current_force
    while system_running:
        try:
            if ser.in_waiting > 0:
                line = ser.readline().decode('utf-8').strip()
                if line.startswith("F:"):
                    current_force = float(line[2:])
                elif line.startswith("ACK_TARGET:"):
                    print(f"ESP32 CONFIRMS TARGET: {line[11:]} N")
            else:
                time.sleep(0.005) # <-- THE CRITICAL FIX: Rest for 5 milliseconds if empty
        except Exception:
            pass

def sort_four_points(pts):
    pts = sorted(pts, key=lambda p: p[1])
    top_two = sorted(pts[:2], key=lambda p: p[0])
    bottom_two = sorted(pts[2:], key=lambda p: p[0])
    tl, tr = top_two[0], top_two[1]
    bl, br = bottom_two[0], bottom_two[1]
    return tl, tr, bl, br

def main():
    global current_force, serial_connected, cloud_queue, system_running 
    
    # --- 0. PRE-TEST INPUT ---
    print("\n==================================")
    print("  CYBER-PHYSICAL CONTROL CENTER")
    print("==================================\n")
    print("--- PID CONTROLLER SETUP ---")
    print("(Press Enter to use safe default values)")
    
    try:
        kp_in = input("Enter Kp (Proportional) [Default 60.0]: ")
        Kp_val = float(kp_in) if kp_in.strip() != "" else 60.0
        
        ki_in = input("Enter Ki (Integral) [Default 0.0]: ")
        Ki_val = float(ki_in) if ki_in.strip() != "" else 0.0
        
        kd_in = input("Enter Kd (Derivative) [Default 0.0]: ")
        Kd_val = float(kd_in) if kd_in.strip() != "" else 0.0
    except ValueError:
        print("Invalid input. Defaulting to safe baseline (Kp:60.0, Ki:0.0, Kd:0.0).")
        Kp_val, Ki_val, Kd_val = 60.0, 0.0, 0.0

    print(f"-> Active Physics Locked: Kp={Kp_val}, Ki={Ki_val}, Kd={Kd_val}")

    # --- MODE SELECTION ---
    print("\n--- TEST MODE SELECTION ---")
    print("[1] True Stress Mode (Original Constant True Stress)")
    print("[2] Engineering Stress Mode (Original Constant Force)")
    print("[3] Custom Step-Loading Mode (Dynamic Phases)")
    print("[4] Blind Hardware PID Tuner (Raw Force, No Camera, CSV Logged)")
    mode_choice = input("Select Mode (1, 2, 3, or 4) [Default 1]: ").strip()
    
    # Variables to hold mode logic
    test_mode = "true"
    mode_name = "True Stress (Constant Stress)"
    target_stress_mpa = 10.0
    step_phases = []
    step_mode_type = "true"
    blind_target_force = 0.0
    blind_duration = 60.0

    if mode_choice == "4":
        test_mode = "blind"
        mode_name = "Blind Hardware PID Tuner"
        try:
            blind_target_force = float(input("\nEnter Target Force (Newtons) [Default 30.0]: ") or 30.0)
            blind_duration = float(input("Enter Tuning Duration (seconds) [Default 60.0]: ") or 60.0)
        except ValueError:
            blind_target_force, blind_duration = 30.0, 60.0
            
    elif mode_choice == "3":
        test_mode = "step"
        print("\n--- STEP-LOADING CONFIGURATION ---")
        try:
            step_mode_in = input("Type of Step-Loading? [1] True Stress  [2] Engineering Stress: ").strip()
            step_mode_type = "engineering" if step_mode_in == "2" else "true"
            mode_name = f"Step-Loading ({'Engineering' if step_mode_type == 'engineering' else 'True'} Stress)"
            
            num_phases = int(input("How many phases? (e.g. 3): ") or 3)
            accumulated_time = 0.0
            
            for i in range(num_phases):
                phase_stress = float(input(f"  -> Phase {i+1} Target Stress (MPa): "))
                phase_duration = float(input(f"  -> Phase {i+1} Duration (seconds, e.g. 3600 for 1h): "))
                accumulated_time += phase_duration
                step_phases.append({'end_time': accumulated_time, 'stress': phase_stress})
                
            print(f"-> Step Profile Locked. Total Duration: {accumulated_time} seconds.")
        except Exception as e:
            print("Configuration error. Falling back to Mode 1.")
            test_mode = "true"
            
    elif mode_choice == "2":
        test_mode = "engineering"
        mode_name = "Engineering Stress (Constant Force)"
        try:
            target_stress_mpa = float(input(f"\nEnter Target {mode_name} (MPa) [Default 10.0]: ") or 10.0)
        except:
            target_stress_mpa = 10.0
            
    else:
        # Default Mode 1 (True Stress)
        test_mode = "true"
        mode_name = "True Stress (Constant Stress)"
        try:
            target_stress_mpa = float(input(f"\nEnter Target {mode_name} (MPa) [Default 10.0]: ") or 10.0)
        except:
            target_stress_mpa = 10.0

    print(f"-> Active Mode Locked: {mode_name}")

    # --- 1. INITIALIZE USB BRIDGE & INJECT PHYSICS ---
    try:
        ser = serial.Serial(ESP_PORT, BAUD_RATE, timeout=0.1)
        serial_connected = True
        print(f"-> HARDWARE LINK SUCCESS: Connected to ESP32 on {ESP_PORT}")
        
        time.sleep(1.5) 
        
        pid_cmd = f"PID:{Kp_val},{Ki_val},{Kd_val}\n"
        ser.write(pid_cmd.encode())
        print("-> PHYSICS INJECTED: ESP32 successfully updated.")
        
        threading.Thread(target=read_serial_data, args=(ser,), daemon=True).start()
    except Exception as e:
        print(f"-> HARDWARE LINK FAILED: Could not open {ESP_PORT}. Camera-Only mode.\n{e}")
        if test_mode == "blind":
            print("Fatal: Blind Tuner requires hardware connection. Exiting.")
            sys.exit()

    # --- 2. LAUNCH CLOUD WORKER ---
    threading.Thread(target=google_sheets_worker).start() 

    # --- CSV SETUP ---
    filename = f"tensile_data_{test_mode}_{int(time.time())}.csv"
    csv_file = open(filename, mode='w', newline='')
    csv_writer = csv.writer(csv_file)
    csv_writer.writerow(["Time_s", "Long_Strain", "Area_mm2", "Target_Stress_MPa", "Target_Force_N", "Actual_Force_N"])

    # =========================================================================
    # --- EXECUTION FORK 1: MODE 4 (BLIND HARDWARE TUNER, NO CAMERA) ---
    # =========================================================================
    if test_mode == "blind":
        print("\n--- LIVE TELEMETRY STREAM (BLIND TUNER) ---")
        print(f">>> TARGET: {blind_target_force} N | DURATION: {blind_duration} s <<<")
        print(">>> PRESS 'CTRL+C' TO EMERGENCY STOP THE MOTOR <<<\n")
        
        # Arm the motor immediately
        ser.write(f"T:{blind_target_force}\n".encode())
        print(f"-> MOTOR ARMED: Target locked at {blind_target_force} N")
        
        start_time = time.time()
        last_log_time = 0.0
        last_cloud_time = 0.0
        
        try:
            while system_running:
                t = time.time() - start_time
                if t >= blind_duration:
                    print("\n-> TUNING COMPLETE: Duration reached.")
                    break
                
                # Fast logging (~10-20 Hz depending on loop speed, capped for clean CSV)
                if t - last_log_time >= 0.05:
                    error = blind_target_force - current_force
                    sys.stdout.write(f"\rTime: {t:.2f}s | Target: {blind_target_force:.1f} N | Actual: {current_force:.2f} N | Error: {error:+.2f} N  ")
                    sys.stdout.flush()
                    
                    row_data = [
                        float(t), 
                        0.0, # No strain in blind mode
                        float(INITIAL_AREA_MM2), # Fixed area
                        0.0, # No target stress in raw force tuner
                        float(blind_target_force), 
                        float(current_force)
                    ]
                    csv_writer.writerow(row_data)
                    
                    # Also push to cloud (downsampled to 1 Hz)
                    if t - last_cloud_time >= 1.0:
                        ser.write("PING\n".encode()) # <--- OBAT PENYELAMAT NYAWAT: Detak Jantung ESP32!
                        cloud_queue.append(row_data)
                        last_cloud_time = t
                        
                    last_log_time = t
                    
                time.sleep(0.01) # Keep CPU load low
                
        except KeyboardInterrupt:
            print("\n\n-> CTRL+C DETECTED: EMERGENCY STOP INITIATED.")
        except Exception as e:
            print(f"\n\n-> FATAL RUNTIME ERROR IN TUNER: {e}") 
        finally:
            system_running = False
            ser.write("STOP\n".encode())
            csv_file.close()
            time.sleep(0.5)
            ser.close()
            print(f"\nData saved successfully to {filename}")
            sys.exit()

    # =========================================================================
    # --- EXECUTION FORK 2: MODES 1, 2, 3 (OPTICAL CAMERA LOOP) ---
    # =========================================================================
    elif test_mode != "blind": 
        try:
            calib_data = np.load('calibration_data.npz')
            mtx, dist = calib_data['mtx'], calib_data['dist']
            print("-> OPTICS: 'calibration_data.npz' loaded.")
        except IOError:
            print("-> ERROR: 'calibration_data.npz' missing!")
            sys.exit()

        cap = cv2.VideoCapture(CAMERA_INDEX, cv2.CAP_DSHOW)
        cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*'MJPG'))
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 4608)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 2592)

        ret, test_frame = cap.read()
        if not ret: return
            
        raw_h, raw_w = test_frame.shape[:2]
        newcameramtx, roi = cv2.getOptimalNewCameraMatrix(mtx, dist, (raw_w, raw_h), 0, (raw_w, raw_h))
        crop_x, crop_y, crop_w, crop_h = roi
        
        thresh_val, min_area, max_area = 140, 300, 1200
        min_circ, max_circ = 0.75, 1.1
        is_zeroed, L0_px, W0_px, start_time = False, 0.0, 0.0, 0.0
        last_cloud_time = 0.0
        filtered_area = INITIAL_AREA_MM2 
        area_alpha = 0.3 
        
        print("\n--- CONTROLS ---")
        print("Press 't' | 'a'/'s' | 'c'/'v' to tune optics.")
        print("Press 'z' to ZERO strain, lock loop, and start logging.")
        print("Press 'q' to quit (Graceful Shutdown).")
        print("------------------\n")

        while system_running:
            ret, frame = cap.read()
            if not ret: break

            undistorted_frame = cv2.undistort(frame, mtx, dist, None, newcameramtx)
            undistorted_frame = undistorted_frame[crop_y:crop_y+crop_h, crop_x:crop_x+crop_w]

            h, w = undistorted_frame.shape[:2]
            
            # --- 1. DEFINE THE ACTIVE ROI COLUMN (Full Height, 700px Width) ---
            roi_width = 700
            center_x = w // 2
            roi_x1 = center_x - roi_width // 2
            roi_x2 = center_x + roi_width // 2
            roi_y1 = 100
            roi_y2 = h-100
            
            gray = cv2.cvtColor(undistorted_frame, cv2.COLOR_BGR2GRAY)
            
            # --- THE ANTI-TWITCH FIX ---
            gray = cv2.GaussianBlur(gray, (27, 27), 0)
            
            # --- WHITE ON BLACK OPTICS FIX ---
            _, thresh = cv2.threshold(gray, thresh_val, 255, cv2.THRESH_BINARY)
            contours, _ = cv2.findContours(thresh, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)

            debug_frame = undistorted_frame.copy()
            
            cv2.rectangle(debug_frame, (roi_x1, roi_y1), (roi_x2, roi_y2), (0, 255, 255), 4)
            cv2.putText(debug_frame, "ACTIVE ROI COLUMN", (roi_x1, 50), cv2.FONT_HERSHEY_SIMPLEX, 1.5, (0, 255, 255), 4)
            
            valid_centroids = []
            v_count, f_count = 1, 1

            for c in contours:
                area = cv2.contourArea(c)
                if area > 50: 
                    M = cv2.moments(c)
                    if M["m00"] == 0: continue
                    cx = M["m10"] / M["m00"]
                    cy = M["m01"] / M["m00"]
                    
                    if not (roi_x1 <= cx < roi_x2 and roi_y1 <= cy < roi_y2):
                        continue

                    perimeter = cv2.arcLength(c, True)
                    if perimeter > 0:
                        circularity = 4 * np.pi * (area / (perimeter * perimeter))
                        x, y, w_box, h_box = cv2.boundingRect(c)

                        if min_area < area < max_area and min_circ < circularity < max_circ:
                            cv2.drawContours(debug_frame, [c], -1, (0, 255, 0), 3)
                            cv2.putText(debug_frame, f"V{v_count}", (x, y - 20), cv2.FONT_HERSHEY_SIMPLEX, 2, (0, 255, 0), 4)
                            hud_text = f"V{v_count}A: {int(area)} | C: {circularity:.2f}"
                            cv2.putText(debug_frame, hud_text, (w - 1100, 150 + (v_count * 100)), cv2.FONT_HERSHEY_SIMPLEX, 2.5, (0, 255, 0), 5)
                            v_count += 1
                            valid_centroids.append((cx, cy))
                        else:
                            if area > 200:
                                cv2.drawContours(debug_frame, [c], -1, (0, 0, 255), 3)
                                if f_count <= 10:
                                    hud_text = f"F{f_count}A: {int(area)} | C: {circularity:.2f}"
                                    cv2.putText(debug_frame, hud_text, (w - 1100, 1100 + (f_count * 100)), cv2.FONT_HERSHEY_SIMPLEX, 2.5, (0, 0, 255), 5)
                                f_count += 1

            if len(valid_centroids) == 4:
                rough_centers = np.array(valid_centroids, dtype=np.float32).reshape(-1, 1, 2)
                criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 100, 0.001)
                refined_centers = cv2.cornerSubPix(gray, rough_centers, (5, 5), (-1, -1), criteria)
                valid_centroids = [tuple(pt[0]) for pt in refined_centers]

                tl, tr, bl, br = sort_four_points(valid_centroids)
                
                cv2.line(debug_frame, (int(tl[0]), int(tl[1])), (int(tr[0]), int(tr[1])), (255, 0, 255), 4)
                cv2.line(debug_frame, (int(bl[0]), int(bl[1])), (int(br[0]), int(br[1])), (255, 0, 255), 4)
                cv2.line(debug_frame, (int(tl[0]), int(tl[1])), (int(bl[0]), int(bl[1])), (255, 0, 255), 4)
                cv2.line(debug_frame, (int(tr[0]), int(tr[1])), (int(br[0]), int(br[1])), (255, 0, 255), 4)
                
                L_current_px = ((bl[1] - tl[1]) + (br[1] - tr[1])) / 2.0 
                W_current_px = ((tr[0] - tl[0]) + (br[0] - bl[0])) / 2.0 

                if not is_zeroed:
                    cv2.putText(debug_frame, "4 DOTS LOCKED: Press 'z' to ZERO strain", (50, 150), cv2.FONT_HERSHEY_SIMPLEX, 3, (0, 0, 255), 6)
                else:
                    eps_L = (L_current_px - L0_px) / L0_px
                    eps_T = (W_current_px - W0_px) / W0_px
                    raw_area = INITIAL_AREA_MM2 * (1 + eps_T)**2
                    
                    filtered_area = (area_alpha * raw_area) + ((1.0 - area_alpha) * filtered_area)
                    current_time = round(time.time() - start_time, 3)
                    
                    # --- FORK: CALCULATION BASED ON CHOSEN MODE ---
                    if test_mode == "step":
                        current_phase_index = -1
                        for i, phase in enumerate(step_phases):
                            if current_time <= phase['end_time']:
                                target_stress_mpa = phase['stress']
                                current_phase_index = i
                                break
                        
                        if current_phase_index == -1:
                            print("\n-> STEP-LOADING COMPLETE! SHUTTING DOWN.")
                            ser.write("STOP\n".encode())
                            system_running = False
                            break
                            
                        if step_mode_type == "true":
                            target_force = target_stress_mpa * filtered_area
                        else:
                            target_force = target_stress_mpa * INITIAL_AREA_MM2

                    elif test_mode == "true":
                        target_force = target_stress_mpa * filtered_area
                    else: 
                        target_force = target_stress_mpa * INITIAL_AREA_MM2

                    if serial_connected:
                        ser.write(f"T:{target_force:.2f}\n".encode())

                    row_data = [
                        float(current_time), 
                        float(eps_L), 
                        float(filtered_area), 
                        float(target_stress_mpa), 
                        float(target_force), 
                        float(current_force)
                    ]

                    csv_writer.writerow(row_data)
                    
                    if current_time - last_cloud_time >= 1.0:
                        cloud_queue.append(row_data)
                        last_cloud_time = current_time

                    cv2.putText(debug_frame, f"Mode: {mode_name}", (50, 150), cv2.FONT_HERSHEY_SIMPLEX, 2, (255, 100, 100), 4)
                    cv2.putText(debug_frame, f"Area: {filtered_area:.2f} mm2", (50, 220), cv2.FONT_HERSHEY_SIMPLEX, 2, (255, 0, 0), 4)
                    cv2.putText(debug_frame, f"Target: {target_force:.1f} N", (50, 290), cv2.FONT_HERSHEY_SIMPLEX, 2, (0, 255, 255), 4)
                    cv2.putText(debug_frame, f"Actual: {current_force:.1f} N", (50, 360), cv2.FONT_HERSHEY_SIMPLEX, 2, (0, 255, 0), 4)
                    
                    if test_mode == "step" and current_phase_index != -1:
                        cv2.putText(debug_frame, f"Phase {current_phase_index+1}/{len(step_phases)} | Timer: {current_time:.1f} s", (50, 430), cv2.FONT_HERSHEY_SIMPLEX, 2, (0, 165, 255), 4)

            crop_size = 700
            center_y = h // 2
            crop_y1, crop_y2 = center_y - crop_size//2, center_y + crop_size//2
            crop_x1, crop_x2 = center_x - crop_size//2, center_x + crop_size//2

            if crop_y1 > 0 and crop_x1 > 0 and crop_y2 < h and crop_x2 < w:
                raw_crop = undistorted_frame[crop_y1:crop_y2, crop_x1:crop_x2].copy()
                thresh_crop = thresh[crop_y1:crop_y2, crop_x1:crop_x2].copy()
                thresh_crop_color = cv2.cvtColor(thresh_crop, cv2.COLOR_GRAY2BGR)

                cv2.putText(raw_crop, "1:1 Raw Pixels", (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 255), 3)
                cv2.putText(thresh_crop_color, "1:1 Threshold Mask", (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 255), 3)
                
                if len(valid_centroids) == 4:
                    sorted_dots = [tl, tr, bl, br] 
                    dot_index = 1
                    for cx, cy in sorted_dots:
                        if crop_x1 <= cx < crop_x2 and crop_y1 <= cy < crop_y2:
                            local_cx, local_cy = int(cx - crop_x1), int(cy - crop_y1)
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

            # --- INDENTATION FIXED: MUST BE INSIDE THE WHILE LOOP ---
            cv2.imshow('Debugger Dashboard', cv2.resize(debug_frame, (1024, 576)))

            key = cv2.waitKey(1) & 0xFF
            if key == ord('q'): 
                system_running = False
                if serial_connected: ser.write("STOP\n".encode())
                print("\n-> Shutting down... waiting for final cloud sync to finish.")
                break
            elif key == ord('z'):
                if len(valid_centroids) == 4:
                    tl, tr, bl, br = sort_four_points(valid_centroids)
                    L0_px = ((bl[1] - tl[1]) + (br[1] - tr[1])) / 2.0 
                    W0_px = ((tr[0] - tl[0]) + (br[0] - bl[0])) / 2.0 
                    is_zeroed = True
                    start_time = time.time()
                    
                    microns_per_pixel = (PHYSICAL_GAUGE_LENGTH_MM / L0_px) * 1000.0
                    tracking_sensitivity = microns_per_pixel * 0.1
                    
                    print(f"\n-> ZERO STATE LOCKED! Mode: {mode_name}")
                    print(f"-> HARDWARE RESOLUTION: {microns_per_pixel:.2f} microns per pixel")
                    print(f"-> TRACKING SENSITIVITY: ~{tracking_sensitivity:.2f} microns")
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

        # --- INDENTATION FIXED: EXECUTES ONLY AFTER THE OPTICAL LOOP BREAKS ---
        cap.release()
        cv2.destroyAllWindows()
        if serial_connected: ser.close()
        csv_file.close()
        print(f"\nData saved successfully to {filename}")

if __name__ == '__main__':
    main()