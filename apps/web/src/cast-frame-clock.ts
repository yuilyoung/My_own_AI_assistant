// Select the clock for each requested frame. A decoder shim may be removed
// between callbacks, including while a borrowed gesture player is retiring.
export function nextCastFrame(
  video: HTMLVideoElement,
  present: (mediaTime: number, decoded: boolean) => void,
) {
  const cancelNative = video.cancelVideoFrameCallback;
  if (
    typeof video.requestVideoFrameCallback === "function" &&
    typeof cancelNative === "function"
  ) {
    const id = video.requestVideoFrameCallback((_now, frame) =>
      present(frame.mediaTime, true),
    );
    return () => cancelNative.call(video, id);
  }
  const id = requestAnimationFrame(() => present(video.currentTime, false));
  return () => cancelAnimationFrame(id);
}
