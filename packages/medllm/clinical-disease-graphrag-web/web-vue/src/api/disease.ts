import { request } from './request'
import { keysToCamel, keysToSnake } from '@/utils/caseConvert'

// 临床病种信息接口类型定义
export interface Disease {
  id: number
  diseaseCode: string
  diseaseName: string
  diseaseNameEn?: string
  pathogenType?: string
  severityLevel?: string
  affectedPlants?: string[]
  distributionArea?: string[]
  occurrenceSeason?: string
  symptoms?: string
  preventionMethods?: string
  economicLoss?: number
  description?: string
  imageBucket?: string
  imageObjectKey?: string
  createTime: string
  updateTime: string
}

export interface DiseaseForm {
  id?: number | undefined
  diseaseCode: string
  diseaseName: string
  diseaseNameEn?: string | undefined
  pathogenType?: string | undefined
  severityLevel?: string | undefined
  affectedPlants?: string[] | undefined
  distributionArea?: string[] | undefined
  occurrenceSeason?: string | undefined
  symptoms?: string | undefined
  preventionMethods?: string | undefined
  economicLoss?: number | undefined
  description?: string | undefined
  imageBucket?: string | undefined
  imageObjectKey?: string | undefined
}

export interface UploadImageResponse {
  bucket: string
  objectKey: string
}

export interface DiseaseQueryParams {
  page?: number
  size?: number
  keyword?: string
}

export interface DiseaseListResponse {
  list: Disease[]
  total: number
  page: number
  size: number
}

export interface DiseaseOption {
  value: number
  label: string
}

// 临床病种信息管理API
export const diseaseApi = {
  // 创建临床病种信息
  create: (data: DiseaseForm) => {
    return request.post<void>('/disease/create', keysToSnake(data))
  },

  // 获取临床病种信息列表
  getList: async (params: DiseaseQueryParams) => {
    const res = await request.get('/disease/list', { params })
    return keysToCamel<DiseaseListResponse>(res)
  },

  // 获取临床病种信息详情
  getDetail: async (id: number) => {
    const res = await request.get(`/disease/detail/${id}`)
    return keysToCamel<Disease>(res)
  },

  // 更新临床病种信息
  update: (id: number, data: DiseaseForm) => {
    return request.put<void>(`/disease/update/${id}`, keysToSnake(data))
  },

  // 删除临床病种信息
  delete: (id: number) => {
    return request.delete<void>(`/disease/delete/${id}`)
  },

  // 获取临床病种选项列表（用于下拉选择）
  getOptions: () => {
    return request.get<DiseaseOption[]>('/disease/options')
  },

  // 获取临床病种统计信息
  getStatistics: async () => {
    const res = await request.get('/disease/statistics')
    return keysToCamel<{
      totalCount: number
      pathogenDistribution: Record<string, number>
      lossStatistics: {
        totalEconomicLoss: number
      }
    }>(res)
  },

  // 上传临床病种图片
  uploadImage: async (file: File) => {
    const formData = new FormData()
    formData.append('file', file)
    const res = await request.post('/disease/upload-image', formData, {
      headers: {
        'Content-Type': 'multipart/form-data'
      }
    })
    return keysToCamel<UploadImageResponse>(res)
  }
}
