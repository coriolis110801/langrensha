// 内存中的一张 PNG 入，左上原点的文字框数组出。失败时不输出画面或文本。
#import <Foundation/Foundation.h>
#import <CoreGraphics/CoreGraphics.h>
#import <Vision/Vision.h>

int main(void) {
    @autoreleasepool {
        NSData *png = NSFileHandle.fileHandleWithStandardInput.readDataToEndOfFile;
        CGDataProviderRef provider = CGDataProviderCreateWithCFData((__bridge CFDataRef)png);
        if (!provider) return 1;
        CGImageRef image = CGImageCreateWithPNGDataProvider(provider, NULL, false,
                                                           kCGRenderingIntentDefault);
        CGDataProviderRelease(provider);
        if (!image) return 1;
        size_t width = CGImageGetWidth(image), height = CGImageGetHeight(image);
        VNImageRequestHandler *handler = [[VNImageRequestHandler alloc] initWithCGImage:image
                                                                                options:@{}];
        CGImageRelease(image);

        VNRecognizeTextRequest *request = [VNRecognizeTextRequest new];
        request.recognitionLevel = VNRequestTextRecognitionLevelAccurate;
        request.recognitionLanguages = @[@"zh-Hans", @"en-US"];
        request.usesLanguageCorrection = NO;
        if (![handler performRequests:@[request] error:NULL]) return 2;

        NSMutableArray *rows = [NSMutableArray array];
        for (VNRecognizedTextObservation *observation in request.results) {
            VNRecognizedText *best = [observation topCandidates:1].firstObject;
            if (best.string.length == 0) continue;
            // Vision 坐标归一化且原点在左下。四边向外取整，限制在输入图内。
            CGRect box = CGRectIntersection(observation.boundingBox, CGRectMake(0, 0, 1, 1));
            if (CGRectIsEmpty(box)) continue;
            [rows addObject:@{
                @"text": best.string, @"confidence": @(best.confidence),
                @"left": @(floor(CGRectGetMinX(box) * width)),
                @"top": @(floor((1 - CGRectGetMaxY(box)) * height)),
                @"right": @(ceil(CGRectGetMaxX(box) * width)),
                @"bottom": @(ceil((1 - CGRectGetMinY(box)) * height))
            }];
        }
        NSData *json = [NSJSONSerialization dataWithJSONObject:rows options:0 error:NULL];
        if (!json) return 3;
        [NSFileHandle.fileHandleWithStandardOutput writeData:json];
        return 0;
    }
}
