import test from "node:test"
import assert from "node:assert/strict"
import {searchSample} from "../src/features/public/sampleSearch.ts"

for (const [query, filter, count] of [
  ["", "Tất cả", 4], ["", "Đã đánh dấu", 2], ["", "PDF", 2],
  ["dự án", "Hình ảnh", 1], ["  DA   LAT ", "Tất cả", 2],
  ["Đà Lạt".normalize("NFD"), "PDF", 1], ["xyz", "Tất cả", 0],
]) {
  test(query + " / " + filter, () => assert.equal(searchSample(query, filter).results.length, count))
}
test("Phân biệt từ khóa không khớp và bộ lọc ẩn kết quả", () => {
  assert.equal(searchSample("lịch trình", "Hình ảnh").hiddenByFilter, true)
  assert.equal(searchSample("xyz", "PDF").hiddenByFilter, false)
})
test("Tìm đúng lịch trình khi dùng bộ lọc PDF", () => {
  const result = searchSample("da lat", "PDF")
  assert.equal(result.foundSchedule, true)
  assert.equal(result.results[0].name, "Lịch trình Đà Lạt.pdf")
  assert.equal(searchSample("da lat", "Hình ảnh").foundSchedule, false)
})
