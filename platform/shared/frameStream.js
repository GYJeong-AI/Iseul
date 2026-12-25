import GLib from 'gi://GLib';

export function readBytes(stream, count, job) {
    // A resolved read may resume after _stopJob took its pending-read snapshot.
    // Never schedule another native read once cancellation has begun.
    if (job.cancellable.is_cancelled())
        return Promise.reject(new Error('Wallpaper read cancelled'));
    const pending = new Promise((resolve, reject) => {
        stream.read_bytes_async(count, GLib.PRIORITY_DEFAULT, job.cancellable, (input, result) => {
            try { resolve(input.read_bytes_finish(result).get_data()); } catch (error) { reject(error); }
        });
    });
    job.pendingReads.add(pending);
    pending.then(() => job.pendingReads.delete(pending), () => job.pendingReads.delete(pending));
    return pending;
}

export async function readExactly(stream, count, job, allowEof = false) {
    // Buffer partial reads natively; each consumer owns its upload/lifetime policy.
    // This avoids copying a frame once for every short pipe read.
    if (stream.get_buffer_size() < count)
        stream.set_buffer_size(count);
    while (stream.get_available() < count) {
        if (job.cancellable.is_cancelled())
            throw new Error('Wallpaper read cancelled');
        const pending = new Promise((resolve, reject) => {
            stream.fill_async(count - stream.get_available(), GLib.PRIORITY_DEFAULT,
                job.cancellable, (input, result) => {
                    try { resolve(input.fill_finish(result)); } catch (error) { reject(error); }
                });
        });
        job.pendingReads.add(pending);
        let received;
        try { received = await pending; }
        finally { job.pendingReads.delete(pending); }
        if (!received) {
            if (!stream.get_available() && allowEof)
                return null;
            throw new Error('Wallpaper decoder returned an incomplete frame');
        }
    }
    const bytes = stream.read_bytes(count, job.cancellable);
    return bytes;
}

