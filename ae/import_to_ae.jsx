// ============================================================
// import_to_ae.jsx
// 把 tang_drive.csv 里【单个】特征列，按降采样间隔导入为 AE 关键帧
// 用法：在 AE 里 文件 > 脚本 > 运行脚本文件... 选这个 jsx
// 运行前请先打开/创建一个合成 (Composition)
// ============================================================

(function () {

    // ---------- 可调参数 ----------
    var CSV_PATH = "/Users/hhh/Documents/homework/works/valueInAI/pr/tang_drive.csv"; // 改成你CSV的实际路径
    var DOWNSAMPLE_STEP = 1; // 每隔多少帧取一个关键帧点，数值越大关键帧越少越好操作
    var FEATURE_NAME = "drive"; // 只改这一个值，选你要调整的列名：
                                 // feel / drive / vocal_peak / loud / bright / vocal / move / floor
    // -------------------------------

    var comp = app.project.activeItem;
    if (!comp || !(comp instanceof CompItem)) {
        alert("请先打开/选中一个合成 (Composition) 再运行此脚本。");
        return;
    }

    var file = new File(CSV_PATH);
    if (!file.exists) {
        alert("找不到文件：" + CSV_PATH + "\n请修改脚本里的 CSV_PATH。");
        return;
    }

    file.open("r");
    var lines = [];
    while (!file.eof) {
        var line = file.readln();
        if (line !== "") lines.push(line);
    }
    file.close();

    var header = lines[0].split(",");
    var colIndex = {};
    for (var i = 0; i < header.length; i++) colIndex[header[i].replace(/\r/g, "")] = i;

    var timeIdx = colIndex["time"];
    if (timeIdx === undefined) {
        alert("CSV 表头里没有找到 time 列，无法按时间打关键帧。");
        return;
    }
    if (colIndex[FEATURE_NAME] === undefined) {
        alert("CSV 表头里没有找到 " + FEATURE_NAME + " 这一列，请检查 FEATURE_NAME 拼写。");
        return;
    }
    var featureIdx = colIndex[FEATURE_NAME];

    app.beginUndoGroup("Import Curve Data - " + FEATURE_NAME);

    // 创建一个 Null 图层来承载 Slider Control
    var nullLayer = comp.layers.addNull();
    nullLayer.name = "DataCurve_" + FEATURE_NAME;

    var fx = nullLayer.Effects.addProperty("ADBE Slider Control");
    fx.name = FEATURE_NAME;
    var slider = fx.property("Slider");

    var keyCount = 0;
    for (var r = 1; r < lines.length; r++) {
        var rowIndex = r - 1;
        if (rowIndex % DOWNSAMPLE_STEP !== 0) continue;

        var cells = lines[r].split(",");
        var t = parseFloat(cells[timeIdx]);
        var v = parseFloat(cells[featureIdx]);
        if (isNaN(t) || isNaN(v)) continue;

        slider.setValueAtTime(t, v);
        keyCount++;
    }

    app.endUndoGroup();

    alert("导入完成！\n图层：DataCurve_" + FEATURE_NAME +
          "\n共导入 " + keyCount + " 个关键帧（每隔 " + DOWNSAMPLE_STEP + " 帧取一个点）。\n" +
          "请在 Timeline 里选中该图层，按 U 显示动画属性，\n" +
          "然后打开 Graph Editor 调整曲线。");

})();
