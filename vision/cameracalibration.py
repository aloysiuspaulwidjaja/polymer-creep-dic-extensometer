import cv2
import numpy as np

# --- CONFIGURATION ---
CAMERA_INDEX = 1

# This is the number of INTERNAL corners, not the number of squares!
# A standard OpenCV checkerboard is 9x6 internal corners.
CHECKERBOARD = (9, 6) 

def main():
    cap = cv2.VideoCapture(CAMERA_INDEX, cv2.CAP_DSHOW)
    
    # Force the exact same 12MP resolution as your extensometer script
    cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*'MJPG'))
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 4608)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 2592)

    ret, test_frame = cap.read()
    if not ret:
        print("Failed to grab camera feed.")
        return

    # Prepare object points (0,0,0), (1,0,0), (2,0,0) ....,(8,5,0)
    objp = np.zeros((CHECKERBOARD[0] * CHECKERBOARD[1], 3), np.float32)
    objp[:, :2] = np.mgrid[0:CHECKERBOARD[0], 0:CHECKERBOARD[1]].T.reshape(-1, 2)

    # Arrays to store object points and image points from all images
    objpoints = [] # 3D point in real world space
    imgpoints = [] # 2D points in image plane

    print("\n--- 12MP LENS CALIBRATION ---")
    print("1. Hold the flat checkerboard in front of the camera.")
    print("2. Press 's' to capture a frame. (Capture 15-20 frames at different angles).")
    print("3. Press 'c' to calculate the math and save 'calibration_data.npz'.")
    print("4. Press 'q' to quit.")
    print("-----------------------------\n")

    captured_frames = 0

    while True:
        ret, frame = cap.read()
        if not ret: break

        display_frame = frame.copy()
        
        # Add HUD
        cv2.putText(display_frame, f"Captured Frames: {captured_frames} / 15+", (50, 150), 
                    cv2.FONT_HERSHEY_SIMPLEX, 3, (0, 255, 0), 6)
        
        # Squish for display so it fits on your laptop screen
        cv2.imshow('Calibration Feed', cv2.resize(display_frame, (1024, 576)))

        key = cv2.waitKey(1) & 0xFF

        if key == ord('q'):
            break
            
        elif key == ord('s'):
            print("\n-> Capturing frame... (This may take a second at 12MP)")
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            
            # Find the chess board corners on the massive 12MP image
            ret_corners, corners = cv2.findChessboardCorners(gray, CHECKERBOARD, None)

            if ret_corners:
                objpoints.append(objp)
                
                # Refine the corner locations to sub-pixel accuracy
                criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 30, 0.001)
                corners2 = cv2.cornerSubPix(gray, corners, (11, 11), (-1, -1), criteria)
                imgpoints.append(corners2)
                
                captured_frames += 1
                print(f"-> SUCCESS! Board detected. Total saved: {captured_frames}")
                
                # Draw and display the corners briefly to confirm
                cv2.drawChessboardCorners(display_frame, CHECKERBOARD, corners2, ret_corners)
                cv2.imshow('Calibration Feed', cv2.resize(display_frame, (1024, 576)))
                cv2.waitKey(500) # Pause for half a second so you can see the colored lines
            else:
                print("-> FAILED: Could not detect all 9x6 corners. Ensure the board is fully in frame and well lit.")

        elif key == ord('c'):
            if captured_frames < 10:
                print(f"\n-> WARNING: You only have {captured_frames} frames. OpenCV recommends at least 15 for good accuracy.")
            else:
                print("\n-> CALCULATING LENS DISTORTION... Please wait.")
                # We pass the raw 12MP frame shape into the math
                ret_calib, mtx, dist, rvecs, tvecs = cv2.calibrateCamera(objpoints, imgpoints, gray.shape[::-1], None, None)
                
                print("-> Math complete! Saving to 'calibration_data.npz'...")
                np.savez('calibration_data.npz', mtx=mtx, dist=dist)
                
                # Calculate re-projection error to grade the calibration quality
                mean_error = 0
                for i in range(len(objpoints)):
                    imgpoints2, _ = cv2.projectPoints(objpoints[i], rvecs[i], tvecs[i], mtx, dist)
                    error = cv2.norm(imgpoints[i], imgpoints2, cv2.NORM_L2)/len(imgpoints2)
                    mean_error += error
                
                print(f"-> CALIBRATION SUCCESSFUL!")
                print(f"-> Total Re-projection Error: {mean_error/len(objpoints):.4f} pixels")
                print("-> You can now press 'q' to quit and run your extensometer script.")

    cap.release()
    cv2.destroyAllWindows()

if __name__ == '__main__':
    main()