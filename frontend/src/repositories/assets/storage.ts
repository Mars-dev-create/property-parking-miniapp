export interface StorageDriver {
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
  removeItem(key: string): void;
}

export class UniStorageDriver implements StorageDriver {
  getItem(key: string): string | null {
    const value = uni.getStorageSync<string>(key);
    return typeof value === "string" && value.length > 0 ? value : null;
  }

  setItem(key: string, value: string): void {
    uni.setStorageSync(key, value);
  }

  removeItem(key: string): void {
    uni.removeStorageSync(key);
  }
}

export class MemoryStorageDriver implements StorageDriver {
  private readonly values = new Map<string, string>();

  getItem(key: string): string | null {
    return this.values.get(key) ?? null;
  }

  setItem(key: string, value: string): void {
    this.values.set(key, value);
  }

  removeItem(key: string): void {
    this.values.delete(key);
  }
}
