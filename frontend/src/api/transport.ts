import type { ApiSuccess } from "@/api/contracts";
import type { RequestOptions } from "@/api/request";

export type ApiRequester = <T>(options: RequestOptions) => Promise<ApiSuccess<T>>;
