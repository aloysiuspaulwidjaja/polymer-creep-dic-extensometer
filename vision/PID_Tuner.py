import serial
import time
import sys

# --- HARDWARE CONFIGURATION ---
ESP_PORT = 'COM3'  # Make sure this matches your ESP32 port
BAUD_RATE = 115200

print("\n==================================")
print("   RAW HARDWARE PID TUNER V1.0")
print("==================================\n")

try:
    kp_in = input("Enter Kp (Proportional) [Default 2.0]: ")
    Kp = float(kp_in) if kp_in.strip() != "" else 2.0
    
    ki_in = input("Enter Ki (Integral) [Default 0.0]: ")
    Ki = float(ki_in) if ki_in.strip() != "" else 0.0
    
    kd_in = input("Enter Kd (Derivative) [Default 0.0]: ")
    Kd = float(kd_in) if kd_in.strip() != "" else 0.0
    
    force_in = input("\nEnter Target Force in Newtons (e.g. 30): ")
    target_force = float(force_in) if force_in.strip() != "" else 30.0
except ValueError:
    print("Invalid input. Please enter numbers only. Exiting.")
    sys.exit()

try:
    # 1. Open the bridge
    ser = serial.Serial(ESP_PORT, BAUD_RATE, timeout=0.1)
    print(f"\n-> HARDWARE LINK SUCCESS: Waking up ESP32 on {ESP_PORT}...")
    time.sleep(1.5) # Critical reboot wait

    # 2. Inject the physics
    ser.write(f"PID:{Kp},{Ki},{Kd}\n".encode())
    print(f"-> PHYSICS INJECTED: Kp={Kp}, Ki={Ki}, Kd={Kd}")
    time.sleep(0.1)

    # 3. Command the pull
    ser.write(f"T:{target_force}\n".encode())
    print(f"-> MOTOR ARMED: Target locked at {target_force} N")

    print("\n--- LIVE TELEMETRY STREAM ---")
    print(">>> PRESS 'CTRL+C' TO EMERGENCY STOP THE MOTOR <<<\n")
    
    start_time = time.time()
    
    # 4. Fast read loop
    while True:
        if ser.in_waiting > 0:
            line = ser.readline().decode('utf-8').strip()
            if line.startswith("F:"):
                actual_force = float(line[2:])
                t = time.time() - start_time
                
                # Calculate the error to show you exactly how far off the PID is
                error = target_force - actual_force
                
                print(f"Time: {t:.2f}s | Target: {target_force:.1f} N | Actual: {actual_force:.2f} N | Error: {error:+.2f} N")
        else:
            time.sleep(0.005)  # <--- THE CRITICAL FIX: Give the CPU a 5ms nap

except KeyboardInterrupt:
    # 5. THE EMERGENCY BRAKE
    print("\n\n-> CTRL+C DETECTED: EMERGENCY STOP INITIATED.")
    try:
        ser.write("T:0.0\n".encode()) # Command the ESP32 to instantly target 0 Newtons
        time.sleep(0.2)
        ser.close()
        print("-> Motor commanded to stop. Hardware safely disconnected.")
    except:
        pass
    sys.exit()
except Exception as e:
    print(f"\n-> FATAL ERROR: {e}")