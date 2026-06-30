// ============================================================
// export_from_ae.jsx
// 纯从 AE 导出 Slider 关键帧数据，输出固定帧数的 CSV。
// AE 里缺少关键帧的帧位（如 3061-3063 中间缺一帧）用线性插值补齐。
// ============================================================

(function () {

    // ---------- 可调参数 ----------
    var OUTPUT_CSV_PATH = "/Users/hhh/Documents/homework/works/valueInAI/ae/tang_drive_merged.csv";
    var REFERENCE_CSV_PATH = "/Users/hhh/Documents/homework/works/valueInAI/pr/tang_drive.csv"; // 仅用于确定总帧数
    var FPS = 25;
    var FEATURE_NAME = "drive"; // 必须和导入时填的一致
    var NULL_LAYER_NAME = "DataCurve_" + FEATURE_NAME;
    // -------------------------------

    var comp = app.project.activeItem;
    if (!comp || !(comp instanceof CompItem)) {
        alert("请先打开包含 " + NULL_LAYER_NAME + " 图层的合成。");
        return;
    }

    var nullLayer = null;
    for (var i = 1; i <= comp.numLayers; i++) {
        if (comp.layer(i).name === NULL_LAYER_NAME) {
            nullLayer = comp.layer(i);
            break;
        }
    }
    if (!nullLayer) {
        alert("没找到名为 " + NULL_LAYER_NAME + " 的图层。");
        return;
    }

    var fx = nullLayer.Effects.property(FEATURE_NAME);
    if (!fx) {
        alert("图层上没找到名为 " + FEATURE_NAME + " 的 Slider Control。");
        return;
    }
    var slider = fx.property("Slider");

    var numKeys = slider.numKeys;
    if (numKeys === 0) {
        alert("这个属性上没有任何关键帧，没有可导出的数据。");
        return;
    }

    // 1. 读出 AE 里实际存在的关键帧：frame -> value
    var keyframeValues = {};
    for (var k = 1; k <= numKeys; k++) {
        var t = slider.keyTime(k);
        var v = slider.keyValue(k);
        var frameNum = Math.round(t * FPS);
        keyframeValues[frameNum] = v;
    }

    // 2. 确定总帧数（frame 0 .. totalFrames-1）
    var totalFrames = 0;
    var refFile = new File(REFERENCE_CSV_PATH);
    if (refFile.exists) {
        refFile.open("r");
        var refLineCount = 0;
        while (!refFile.eof) {
            var refLine = refFile.readln();
            if (refLine !== "") refLineCount++;
        }
        refFile.close();
        totalFrames = refLineCount - 1; // 减去表头
    }
    if (totalFrames <= 0) {
        totalFrames = Math.round(comp.duration * FPS) + 1;
    }

    // 3. 排序已知关键帧帧号
    var sortedKeyframeFrames = [];
    for (var frameKey in keyframeValues) {
        if (keyframeValues.hasOwnProperty(frameKey)) {
            sortedKeyframeFrames.push(parseInt(frameKey, 10));
        }
    }
    sortedKeyframeFrames.sort(function (a, b) { return a - b; });

    if (sortedKeyframeFrames.length === 0) {
        alert("未能从 AE 解析出任何有效关键帧。");
        return;
    }

    // 4. 线性插值：缺关键帧的帧位在相邻关键帧之间补值
    function valueAtFrame(frame) {
        if (keyframeValues.hasOwnProperty(frame)) {
            return keyframeValues[frame];
        }

        var prevFrame = null;
        var nextFrame = null;
        for (var i = 0; i < sortedKeyframeFrames.length; i++) {
            var kf = sortedKeyframeFrames[i];
            if (kf < frame) {
                prevFrame = kf;
            } else if (kf > frame && nextFrame === null) {
                nextFrame = kf;
                break;
            }
        }

        if (prevFrame === null) {
            return keyframeValues[sortedKeyframeFrames[0]];
        }
        if (nextFrame === null) {
            return keyframeValues[sortedKeyframeFrames[sortedKeyframeFrames.length - 1]];
        }

        var v0 = keyframeValues[prevFrame];
        var v1 = keyframeValues[nextFrame];
        var alpha = (frame - prevFrame) / (nextFrame - prevFrame);
        return v0 + alpha * (v1 - v0);
    }

    var outLines = ["frame,time," + FEATURE_NAME];
    var directCount = 0;
    var interpolatedCount = 0;

    for (var f = 0; f < totalFrames; f++) {
        var timeSec = (f / FPS).toFixed(4);
        var value;
        if (keyframeValues.hasOwnProperty(f)) {
            value = keyframeValues[f];
            directCount++;
        } else {
            value = valueAtFrame(f);
            interpolatedCount++;
        }
        outLines.push(f + "," + timeSec + "," + value.toFixed(5));
    }

    // 5. 写出纯 AE 导出文件
    var outFile = new File(OUTPUT_CSV_PATH);
    outFile.open("w");
    outFile.write(outLines.join("\n"));
    outFile.close();

    var missingKeyframeCount = totalFrames - sortedKeyframeFrames.length;
    alert("导出完成！\n" +
          "总帧数：" + totalFrames + "（frame 0 ~ " + (totalFrames - 1) + "）\n" +
          "AE 关键帧：" + sortedKeyframeFrames.length + " 个\n" +
          "直接取值：" + directCount + " 帧\n" +
          "插值补齐：" + interpolatedCount + " 帧\n" +
          "（相对总帧数缺少 " + missingKeyframeCount + " 个关键帧位，已用线性插值补全）\n\n" +
          "文件已保存到：" + OUTPUT_CSV_PATH);

})();
