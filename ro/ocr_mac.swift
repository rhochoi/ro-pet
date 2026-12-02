import Foundation
import Vision
import PDFKit
import AppKit

func recognize(_ handler: VNImageRequestHandler) throws -> [String] {
    let request = VNRecognizeTextRequest()
    request.revision = VNRecognizeTextRequestRevision3
    request.recognitionLevel = .accurate
    request.recognitionLanguages = ["ko-KR", "en-US"]
    request.usesLanguageCorrection = true
    try handler.perform([request])
    return (request.results ?? []).compactMap { $0.topCandidates(1).first?.string }
}

func compactFeature(_ fp: VNFeaturePrintObservation) -> String {
    guard fp.elementType == .float, fp.elementCount >= 64 else { return "" }
    let count = fp.elementCount
    let bins = 64
    var pooled = [Float](repeating: 0, count: bins)
    fp.data.withUnsafeBytes { raw in
        guard let ptr = raw.bindMemory(to: Float.self).baseAddress else { return }
        for i in 0..<count {
            pooled[(i * bins) / count] += ptr[i]
        }
    }
    var norm: Float = 0
    for v in pooled { norm += v * v }
    norm = sqrt(norm)
    guard norm > 1e-6 else { return "" }
    var out = pooled.map { $0 / norm }
    return Data(bytes: &out, count: bins * MemoryLayout<Float>.size).base64EncodedString()
}

for path in CommandLine.arguments.dropFirst() {
    autoreleasepool {
        var text = "", lines = 0, pages = 0, error = ""
        var tags: [String] = []
        var feature = ""
        let url = URL(fileURLWithPath: path)
        do {
            if url.pathExtension.lowercased() == "pdf" {
                guard let document = PDFDocument(url: url), !document.isLocked else {
                    throw NSError(domain: "OCR", code: 1)
                }
                pages = document.pageCount
                for number in 0..<min(pages, 20) {
                    try autoreleasepool {
                        guard let page = document.page(at: number) else {
                            throw NSError(domain: "OCR", code: 2)
                        }
                        let bounds = page.bounds(for: .mediaBox)
                        guard bounds.width > 0, bounds.height > 0 else {
                            throw NSError(domain: "OCR", code: 3)
                        }
                        // shortcut: 긴 변 2400px 렌더링, 작은 글자 누락 실측 시 해상도를 조정한다.
                        let scale = min(2, 2400 / max(bounds.width, bounds.height))
                        let size = NSSize(width: bounds.width * scale, height: bounds.height * scale)
                        let thumbnail = page.thumbnail(of: size, for: .mediaBox)
                        guard let image = thumbnail.cgImage(forProposedRect: nil, context: nil, hints: nil) else {
                            throw NSError(domain: "OCR", code: 4)
                        }
                        let recognized = try recognize(VNImageRequestHandler(cgImage: image))
                        text += "[p.\(number + 1)]\n" + recognized.joined(separator: "\n") + "\n"
                        lines += recognized.count
                    }
                }
            } else {
                let handler = VNImageRequestHandler(url: url)
                let recognized = try recognize(handler)
                text = recognized.joined(separator: "\n")
                lines = recognized.count
                pages = 1
                let classifyReq = VNClassifyImageRequest()
                let featureReq = VNGenerateImageFeaturePrintRequest()
                try? handler.perform([classifyReq, featureReq])
                tags = (classifyReq.results ?? []).filter { $0.confidence >= 0.08 }.prefix(15).map { $0.identifier }
                if let fp = featureReq.results?.first {
                    feature = compactFeature(fp)
                }
            }
        } catch _ {
            // 오류 설명에는 원본 경로나 내용이 포함될 수 있다.
            text = ""
            error = "OCR 미지원 또는 인식 실패"
        }
        let result: [String: Any] = ["path": path, "text": text, "lines": lines,
                                     "pages": pages, "error": error, "tags": tags, "feature": feature]
        if let data = try? JSONSerialization.data(withJSONObject: result) {
            FileHandle.standardOutput.write(data)
            FileHandle.standardOutput.write(Data([10]))
        }
    }
}
