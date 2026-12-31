interface Toast {
  id: number;
  text: string;
  error: boolean;
}

class Toasts {
  items = $state<Toast[]>([]);
  private next = 1;

  private add(text: string, error: boolean) {
    const id = this.next++;
    this.items.push({ id, text, error });
    setTimeout(() => (this.items = this.items.filter((t) => t.id !== id)), 5000);
  }

  message(text: string) {
    this.add(text, false);
  }

  error(e: unknown) {
    this.add(e instanceof Error ? e.message : String(e), true);
  }
}

export const toasts = new Toasts();
