from pathlib import Path
import json
import sys

lab, edition = Path(sys.argv[1]), sys.argv[2]
previous = lab / edition
latest = lab / "framed" / edition
source = (previous / "browser.js").read_text(encoding="utf-8-sig")
fixture, active = [json.loads((folder / "ready.json").read_bytes()) for folder in (previous, latest)]
assert fixture["board"] == active["board"]
source = source.replace(fixture["origin"], active["origin"])
old = "      const shot = name => page.screenshot({path: device + '-' + key + '-' + name + '.png', animations: 'disabled'});"
assert source.count(old) == 1
source = source.replace(old, """      const visible_states = {};
      const resetDocumentScroll = () => page.evaluate(() => {
        window.scrollTo({left: 0, behavior: 'instant'});
        for (const node of [document.documentElement, document.body, document.getElementById('root')]) {
          if (node) node.scrollLeft = 0;
        }
      });
      const shot = async (name, witness) => {
        await resetDocumentScroll();
        await witness.scrollIntoViewIfNeeded();
        await resetDocumentScroll();
        const box = await witness.boundingBox();
        const inFrame = box && box.x + box.width / 2 >= 0 && box.x + box.width / 2 <= viewport.width &&
          box.y >= 0 && box.y + box.height <= viewport.height;
        assert(inFrame, device + ' ' + key + ' ' + name + ' was outside the capture: ' + JSON.stringify(box));
        visible_states[name] = true;
        await page.screenshot({path: device + '-' + key + '-' + name + '.png', animations: 'disabled'});
      };""")
source = source.replace("await shot('loading');", "await shot('loading', loading);")
source = source.replace("await shot('error');", """await shot('error', isTasks ? error.getByRole('button', {name:'Retry', exact:true}) : error);
        const dismiss = page.getByRole('button', {name:'Dismiss notification', exact:true}).filter({visible:true});
        for (const control of await dismiss.all()) await control.click();
        await dismiss.first().waitFor({state:'hidden'});""")
source = source.replace("await shot('empty');", "await shot('empty', empty);")
source = source.replace("empty_column_count: isTasks", "visible_states,\n          empty_column_count: isTasks")
(latest / "browser.js").write_text(source, encoding="utf-8", newline="\n")
for name in ("first-attempt.log", "second-attempt.log"):
    (latest / name).write_bytes((previous / name).read_bytes())

