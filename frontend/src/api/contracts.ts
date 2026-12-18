export type ApiMeta = {
  request_id: string;
};

export type ApiSuccess<T> = {
  data: T;
  meta: ApiMeta;
};

export type ApiErrorDetails =
  | Record<string, unknown>
  | Array<Record<string, unknown>>;

export type ApiErrorInfo = {
  code: string;
  message: string;
  request_id: string;
  details: ApiErrorDetails;
};

export type ApiErrorResponse = {
  error: ApiErrorInfo;
};

// 统计模块 DTO 以 FastAPI OpenAPI 快照为事实源；具体请求通过 typed service facade 发出。
export type {
  OccupancyStatistics,
  ParkingStatisticsCard,
  PropertyFeeArrearsData,
  PropertyFeeStatisticsCard,
  StatisticsDashboard,
  StatisticsDataType,
  StatisticsFilterOptions,
  StatisticsFilters,
  StatisticsOverview,
  StatisticsSummary,
  StatisticsTrends,
  StatisticsExportKey,
  TrendChartModel,
} from "@/services/statistics";
