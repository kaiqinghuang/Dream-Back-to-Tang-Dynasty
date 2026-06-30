// ============================================================
// export_from_ae.jsx
// 只导出 AE 里实际存在的关键帧（不做补全插值），
// 然后用这些关键帧的值，替换原始CSV里对应行的对应列，
// 其余没有调整过的帧，保持原始CSV的数值不变。
// ============================================================

(function () {

    // ---------- 可调参数 ----------
    var ORIGINAL_CSV_PATH = "/Users/hhh/Documents/homework/works/valueInAI/pr/tang_drive.csv";  // 原始完整表格路径
    var OUTPUT_CSV_PATH    = "/Users/hhh/Documents/homework/works/valueInAI/ae/tang_drive_merged.csv"; // 合并后输出到这里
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
    var editedFrames = {}; // key: frame序号(整数), value: 数值
    for (var k = 1; k <= numKeys; k++) {
        var t = slider.keyTime(k);
        var v = slider.keyValue(k);
        var frameNum = Math.round(t * FPS);
        editedFrames[frameNum] = v;
    }

    // 2. 读取原始CSV
    var inFile = new File(ORIGINAL_CSV_PATH);
    if (!inFile.exists) {
        alert("找不到原始表格：" + ORIGINAL_CSV_PATH);
        return;
    }
    inFile.open("r");
    var lines = [];
    while (!inFile.eof) {
        var line = inFile.readln();
        if (line !== "") lines.push(line);
    }
    inFile.close();

    var header = lines[0].split(",");
    var colIndex = {};
    for (var c = 0; c < header.length; c++) colIndex[header[c].replace(/\r/g, "")] = c;

    if (colIndex[FEATURE_NAME] === undefined) {
        alert("原始CSV里没有找到 " + FEATURE_NAME + " 这一列。");
        return;
    }
    var featureCol = colIndex[FEATURE_NAME];

    // 3. 逐行替换：命中AE关键帧的行替换数值，其余保留原值
    var replacedCount = 0;
    var outLines = [lines[0]]; // 表头原样保留

    for (var r = 1; r < lines.length; r++) {
        var rowIndex = r - 1; // 数据行号，从0开始，对应 frame
        var cells = lines[r].split(",");

        if (editedFrames.hasOwnProperty(rowIndex)) {
            cells[featureCol] = editedFrames[rowIndex].toFixed(5);
            replacedCount++;
        }
        outLines.push(cells.join(","));
    }

    // 4. 写出合并后的文件
    var outFile = new File(OUTPUT_CSV_PATH);
    outFile.open("w");
    outFile.write(outLines.join("\n"));
    outFile.close();

    alert("导出完成！\n" +
          "AE里共有 " + numKeys + " 个关键帧，\n" +
          "实际替换了原表格中 " + replacedCount + " 行的 " + FEATURE_NAME + " 数值，\n" +
          "其余行保留原始数据不变。\n\n" +
          "合并后文件已保存到：" + OUTPUT_CSV_PATH);

})();