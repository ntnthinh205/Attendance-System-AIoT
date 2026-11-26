# Camera quality calibration

U001/N08 requires a single clear face; C02 keeps this gate on the device. The
gate in `esp32s3-firmware/main/face_quality.h` rejects multiple faces, small/cropped
faces, unreliable landmarks, nonfrontal poses, bad exposure and blur before
embedding. Failed frames cannot enter attendance or enrollment. They also do not
count as a no-face interval for presence rearming.

Pixel checks sample the original decoded RGB face region, every other pixel,
without extra frame buffers. Mean luma and the fraction below 16/above 239 detect
exposure problems. Variance of a four-neighbor Laplacian measures sharpness.
Thresholds in `esp32s3-firmware/face_quality.json` are currently **provisional**:
variance 40, mean luma 25–235 and clipped fraction at most 0.60. These are
development starting values, not measured performance or accepted calibration.

Before acceptance, capture independent Validation trials on the intended camera
at the specified 0.5 ± 0.1 m, including normal/weak lighting, deliberate motion,
defocus, overexposure and underexposure. Record `@FACE.quality` metrics and actual
accept/reject labels without recording biometric vectors. Choose thresholds from
Validation, report false rejects/accepts for each condition, record the camera and
firmware/config revision, then freeze all quality/matching settings before Test.
Do not lower a threshold merely to pass a Test case. Rebuild after changing JSON.

The S3 development board cannot prove classic ESP32-CAM performance. Full N07
accuracy trials, N04 timing and C18 resource measurements remain separate gates.
