class Worker:
    def __init__(self, queue, handler):
        self.queue = queue
        self.handler = handler

    def run_once(self):
        job = self.queue.claim()
        if job is None:
            return None
        try:
            self.handler(job.payload)
        except Exception:
            self.queue.nack(job.id, job.token)
        else:
            self.queue.ack(job.id, job.token)
        return job.id
