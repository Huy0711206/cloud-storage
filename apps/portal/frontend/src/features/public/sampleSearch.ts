const sampleFiles = [
  {name:"Đà Lạt.jpg", folder:"Ảnh chuyến đi", size:"4,8 MB", starred:true, kind:"Hình ảnh"},
  {name:"Lịch trình Đà Lạt.pdf", folder:"Tài liệu", size:"320 KB", starred:false, kind:"PDF"},
  {name:"Kế hoạch dự án.pdf", folder:"Công việc", size:"1,2 MB", starred:true, kind:"PDF"},
  {name:"Bìa dự án.png", folder:"Thiết kế", size:"860 KB", starred:false, kind:"Hình ảnh"},
]

export const filters = ["Tất cả", "Hình ảnh", "PDF", "Đã đánh dấu"] as const
export type SampleFilter = typeof filters[number]

function normalize(text: string) {
  return text.trim().toLowerCase().normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "").replace(/đ/g, "d").replace(/\s+/g, " ")
}

export function searchSample(query: string, filter: SampleFilter) {
  const keyword = normalize(query)
  const matches = sampleFiles.filter(file => normalize(file.name).includes(keyword))
  const results = matches.filter(file => filter === "Tất cả" ||
    (filter === "Đã đánh dấu" ? file.starred : file.kind === filter))
  return {
    keyword, results, total: sampleFiles.length,
    hiddenByFilter: matches.length > results.length,
    foundSchedule: keyword === "da lat" && filter === "PDF" && results.length === 1,
  }
}
