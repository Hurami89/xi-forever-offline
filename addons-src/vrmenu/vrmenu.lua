addon.name    = 'vrmenu';
addon.author  = 'xi-forever-offline';
addon.version = '1.0';
addon.desc    = 'Native Steam Frame VR settings menu, bottom dock, and ray pointer: /vr opens settings';

require('common');
local imgui = require('imgui');

local open = { false };
local last_toggle_seq = nil;
local last_wheel = nil;
local prev_pointer_active = false;

local AA_LABELS = { [0] = 'Off', [1] = 'TAA + RCAS', [2] = 'FXAA' };
local SHADOW_LABELS = { [0] = 'Off', [1] = 'Contact Ovals', [2] = 'Actor SM', [3] = 'Actor + Static SM' };

local EYE_PRESETS = {
    { label = '0.75x (1280)', scale = 0.75 },
    { label = '1.00x (1728)', scale = 1.00 },
    { label = '1.15x (1984)', scale = 1.15 },
    { label = '1.25x (2176)', scale = 1.25 },
    { label = '1.50x (2592)', scale = 1.50 },
};

local UI_PRESETS = {
    { label = '1280x720',  w = 1280, h = 720 },
    { label = '1920x1080', w = 1920, h = 1080 },
    { label = '2560x1080', w = 2560, h = 1080 },
    { label = '2560x1440', w = 2560, h = 1440 },
    { label = '3440x1440', w = 3440, h = 1440 },
};

local function round_eye_dim(base, scale)
    local s = math.max(0.5, math.min(2.5, scale));
    local raw = base * s;
    local v = math.floor((raw + 16.0) / 32.0) * 32;
    if v < 512 then v = 512; end
    return v;
end

local function vr_cmd(line)
    if xi and xi.vr and xi.vr.cmd then
        xi.vr.cmd(line);
    end
end

local function draw_vr_dock(im, dl, dx, dy, st)
    -- All ImU32 colors are 0xAABBGGRR (ABGR).
    local col_shadow     = 0x42000000;
    local col_bar_bg     = 0xAE1D1916;
    local col_bar_border = 0x36FFFFFF;
    local col_pill_idle  = 0x14FFFFFF;
    local col_pill_hover = 0x36FFFFFF;
    local col_pill_act   = 0x9CC49038;
    local col_rim_hover  = 0x88FFE4A0;
    local col_rim_act    = 0xB8FFE6B0;
    local col_text       = 0xE6F2EEEA;
    local col_text_act   = 0xFFFFFFFF;
    local col_hint       = 0x88EAE6E0;
    local col_hint_sh    = 0x66000000;
    local col_arc_sh     = 0x40000000;
    local col_arc_idle   = 0x78F5F0EB;
    local col_arc_hi     = 0xEAFFE4A0;
    local col_outline    = 0x66FFE2A0;

    local drag_mode = st.drag_mode or 0;
    local hover_zone = st.hover_zone or 0;
    local lying = st.lying == true;
    local width_deg = math.floor((st.ui_size or 70) + 0.5);

    if drag_mode ~= 0 then
        dl:AddRect({ 4, 4 }, { dx - 4, dy - 4 }, col_outline, 14.0, 0, 1.5);
    end

    -- Bottom-right curved resize arc matching vr_hit_uv_control (u >= 0.940, v >= 0.895).
    local arc_hi = (hover_zone == 7 or drag_mode == 4);
    local arc_col = arc_hi and col_arc_hi or col_arc_idle;
    local arc_r = 36.0;
    local arc_cx = dx - 52.0;
    local arc_cy = dy - 52.0;
    local a0 = 0.12;
    local a1 = math.pi * 0.5 - 0.12;
    local segs = 12;
    local thick_arc = arc_hi and 4.2 or 3.5;
    local thick_sh = thick_arc + 3.0;
    local first_x, first_y, last_x, last_y;
    for i = 0, segs - 1 do
        local t0 = a0 + (a1 - a0) * (i / segs);
        local t1 = a0 + (a1 - a0) * ((i + 1) / segs);
        local x0 = arc_cx + math.cos(t0) * arc_r;
        local y0 = arc_cy + math.sin(t0) * arc_r;
        local x1 = arc_cx + math.cos(t1) * arc_r;
        local y1 = arc_cy + math.sin(t1) * arc_r;
        if i == 0 then first_x, first_y = x0, y0; end
        if i == segs - 1 then last_x, last_y = x1, y1; end
        if dl.AddLine ~= nil then
            dl:AddLine({ x0, y0 + 1.0 }, { x1, y1 + 1.0 }, col_arc_sh, thick_sh);
            dl:AddLine({ x0, y0 }, { x1, y1 }, arc_col, thick_arc);
        end
    end
    if first_x ~= nil then
        dl:AddCircleFilled({ first_x, first_y }, thick_arc * 0.5, arc_col, 10);
        dl:AddCircleFilled({ last_x, last_y }, thick_arc * 0.5, arc_col, 10);
    end

    -- Frosted-glass bottom pill dock matching vr_hit_uv_control UV bounds.
    local bar_x0 = dx * 0.235;
    local bar_x1 = dx * 0.765;
    local bar_y0 = dy * 0.922;
    local bar_y1 = dy * 0.980;
    dl:AddRectFilled({ bar_x0, bar_y0 + 3.0 }, { bar_x1, bar_y1 + 3.0 }, col_shadow, 26.0);
    dl:AddRectFilled({ bar_x0, bar_y0 }, { bar_x1, bar_y1 }, col_bar_bg, 26.0);
    dl:AddRect({ bar_x0, bar_y0 }, { bar_x1, bar_y1 }, col_bar_border, 26.0, 0, 1.0);

    local hint = 'Grip: Exit Pointer   |   Stick Click: Recenter   |   LB/RB: Lying / Move';
    local hw, hh = #hint * 6.5, 14.0;
    if im.CalcTextSize ~= nil then
        local ok, cw, ch = pcall(im.CalcTextSize, hint);
        if ok and type(cw) == 'number' and type(ch) == 'number' then
            hw, hh = cw, ch;
        elseif ok and type(cw) == 'table' then
            hw = tonumber(cw.x or cw[1]) or hw;
            hh = tonumber(cw.y or cw[2]) or hh;
        end
    end
    local hx = dx * 0.5 - hw * 0.5;
    local hy = bar_y0 - 20.0 - hh * 0.5;
    dl:AddText({ hx + 1.0, hy + 1.0 }, col_hint_sh, hint);
    dl:AddText({ hx, hy }, col_hint, hint);

    local pills = {
        { zone = 1, u0 = 0.243, u1 = 0.321, label = 'Move', active = (drag_mode == 1 or drag_mode == 5) },
        { zone = 2, u0 = 0.329, u1 = 0.415, label = string.format('Size %d', width_deg), active = (drag_mode == 2) },
        { zone = 3, u0 = 0.423, u1 = 0.529, label = lying and 'Lying: On' or 'Lying: Off', active = lying },
        { zone = 4, u0 = 0.537, u1 = 0.607, label = 'Center', active = false },
        { zone = 5, u0 = 0.615, u1 = 0.677, label = 'Reset', active = false },
        { zone = 8, u0 = 0.685, u1 = 0.757, label = 'Menu', active = open[1] },
    };

    local py0 = bar_y0 + (bar_y1 - bar_y0) * 0.14;
    local py1 = bar_y1 - (bar_y1 - bar_y0) * 0.14;
    local pcy = (py0 + py1) * 0.5;
    for _, pl in ipairs(pills) do
        local px0 = dx * pl.u0;
        local px1 = dx * pl.u1;
        local pcx = (px0 + px1) * 0.5;
        local is_hov = (hover_zone == pl.zone);
        local col = pl.active and col_pill_act or (is_hov and col_pill_hover or col_pill_idle);
        dl:AddRectFilled({ px0, py0 }, { px1, py1 }, col, 18.0);
        if pl.active then
            dl:AddRect({ px0, py0 }, { px1, py1 }, col_rim_act, 18.0, 0, 1.0);
        elseif is_hov then
            dl:AddRect({ px0, py0 }, { px1, py1 }, col_rim_hover, 18.0, 0, 1.0);
        end
        local tw, th = #pl.label * 7.0, 14.0;
        if im.CalcTextSize ~= nil then
            local ok, cw, ch = pcall(im.CalcTextSize, pl.label);
            if ok and type(cw) == 'number' and type(ch) == 'number' then
                tw, th = cw, ch;
            elseif ok and type(cw) == 'table' then
                tw = tonumber(cw.x or cw[1]) or tw;
                th = tonumber(cw.y or cw[2]) or th;
            end
        end
        dl:AddText({ pcx - tw * 0.5, pcy - th * 0.5 }, pl.active and col_text_act or col_text, pl.label);
    end
end

local function poll_pointer_and_dock(st)
    local io_obj = imgui.GetIO();
    local dx, dy = 1920, 1080;
    if io_obj ~= nil and io_obj.DisplaySize ~= nil then
        local rx = tonumber(io_obj.DisplaySize.x or io_obj.DisplaySize[1]);
        local ry = tonumber(io_obj.DisplaySize.y or io_obj.DisplaySize[2]);
        if rx ~= nil and ry ~= nil and rx > 0 and ry > 0 then
            dx, dy = rx, ry;
        end
    end

    if st.dock_open then
        local dl = imgui.GetForegroundDrawList();
        if dl ~= nil then
            draw_vr_dock(imgui, dl, dx, dy, st);
        end
    end

    if st.pointer_active then
        local mx = (st.pointer_u or 0.5) * dx;
        local my = (st.pointer_v or 0.5) * dy;
        local wheel = st.pointer_wheel or 0.0;
        local dw = 0.0;
        if last_wheel == nil then
            last_wheel = wheel;
        else
            dw = wheel - last_wheel;
            if math.abs(dw) >= 0.05 then
                last_wheel = wheel;
            else
                dw = 0.0;
            end
        end

        if (st.hover_zone or 0) == 0 and (st.drag_mode or 0) == 0 then
            xi.vr.mouse(true, mx, my, st.pointer_lmb == true, st.pointer_rmb == true, dw);
        else
            xi.vr.mouse(false, 0, 0, false, false, 0);
        end
        prev_pointer_active = true;

        local dl = imgui.GetForegroundDrawList();
        if dl ~= nil then
            local lmb = st.pointer_lmb == true;
            dl:AddCircle({ mx, my }, 9.0, 0xCC000000, 16, 2.5);
            dl:AddCircle({ mx, my }, 7.5, lmb and 0xFFFFE066 or 0xFFFFFFFF, 16, 1.8);
            dl:AddCircleFilled({ mx, my }, 2.2, lmb and 0xFFFFE066 or 0xFF7AC0D9, 12);
        end
    elseif prev_pointer_active then
        xi.vr.mouse(false, 0, 0, false, false, 0);
        last_wheel = nil;
        prev_pointer_active = false;
    end
end

local function draw_panel_tab(st)
    imgui.Spacing();
    imgui.TextDisabled('Drag or tune the curved 2D UI panel live.');
    imgui.Spacing();

    local dist = { st.ui_dist or 1.5 };
    if imgui.SliderFloat('Distance (m)', dist, 0.50, 5.00, '%.2f') then
        vr_cmd(string.format('vr ui_dist %.3f', dist[1]));
    end

    local size = { st.ui_size or 70.0 };
    if imgui.SliderFloat('Panel Width (deg)', size, 20.0, 140.0, '%.0f') then
        vr_cmd(string.format('vr ui_size %.2f', size[1]));
    end

    local down = { st.ui_down or 10.0 };
    if imgui.SliderFloat('Vertical Tilt (deg)', down, -60.0, 60.0, '%.1f') then
        vr_cmd(string.format('vr ui_down %.2f', down[1]));
    end

    local yaw = { st.ui_yaw or 0.0 };
    if imgui.SliderFloat('Horizontal Yaw (deg)', yaw, -75.0, 75.0, '%.1f') then
        vr_cmd(string.format('vr ui_yaw %.2f', yaw[1]));
    end

    imgui.Spacing();
    if imgui.Button('Recenter View', { 130, 0 }) then
        vr_cmd('vr recenter');
    end
    imgui.SameLine();
    if imgui.Button('Keyboard', { 110, 0 }) then
        vr_cmd('vr kb');
    end
    imgui.SameLine();
    if imgui.Button('Reset Panel', { 120, 0 }) then
        vr_cmd('vr reset_panel');
    end

    imgui.Spacing();
    imgui.Separator();
    imgui.Spacing();

    local lying = { st.lying == true };
    if imgui.Checkbox('Lying-Down Mode (tilts horizon + recenters)', lying) then
        vr_cmd(string.format('vr lying %d', lying[1] and 1 or 0));
    end

    local follow = { st.follow == true };
    if imgui.Checkbox('Camera Follows Head', follow) then
        vr_cmd(string.format('vr follow %d', follow[1] and 1 or 0));
    end

    local level = { st.level == true };
    if imgui.Checkbox('Lock Horizon Level', level) then
        vr_cmd(string.format('vr level %d', level[1] and 1 or 0));
    end

    imgui.Spacing();
    imgui.Separator();
    imgui.TextDisabled('Controller shortcuts (click Grip to toggle pointer):');
    imgui.TextDisabled('  Double Grip: Toggle SteamVR virtual keyboard');
    imgui.TextDisabled('  Grip: Enter/exit pointer & bottom dock');
    imgui.TextDisabled('  Same-hand Bumper (hold): Move panel (stick: dist/size)');
    imgui.TextDisabled('  Other-hand Bumper: Toggle Lying-Down Mode');
    imgui.TextDisabled('  Stick Click: Recenter view immediately');
end

local function draw_graphics_tab(st)
    imgui.Spacing();
    imgui.Text('Anti-Aliasing Mode');
    local aa = st.aa_mode or 1;
    if imgui.RadioButton('Off', aa == 0) then
        vr_cmd('vr aa 0');
    end
    imgui.SameLine();
    if imgui.RadioButton('TAA + RCAS', aa == 1) then
        vr_cmd('vr aa 1');
    end
    imgui.SameLine();
    if imgui.RadioButton('FXAA', aa == 2) then
        vr_cmd('vr aa 2');
    end

    imgui.Spacing();
    local sharp = { st.taa_sharp or 45 };
    if imgui.SliderInt('RCAS Sharpening (%)', sharp, 0, 100) then
        vr_cmd(string.format('vr taasharp %d', sharp[1]));
    end

    imgui.Spacing();
    imgui.Separator();
    imgui.Spacing();
    imgui.Text('Texture Filtering');

    imgui.Text('Anisotropic Filtering:');
    local cur_aniso = st.max_aniso or 8;
    for _, an in ipairs({ 1, 2, 4, 8, 16 }) do
        imgui.SameLine();
        local sel = (cur_aniso == an);
        if sel then imgui.PushStyleColor(ImGuiCol_Button, { 0.72, 0.54, 0.20, 0.90 }); end
        if imgui.Button(string.format('%dx##aniso', an)) then
            vr_cmd(string.format('vr aniso %d', an));
        end
        if sel then imgui.PopStyleColor(); end
    end

    local mb = { (st.mip_bias or -100) * 0.01 };
    if imgui.SliderFloat('Texture Mip Bias', mb, -2.0, 1.0, '%.2f') then
        vr_cmd(string.format('vr mipbias %d', math.floor(mb[1] * 100.0 + 0.5)));
    end
    if imgui.Button('Reset Mip Bias (-1.00)') then
        vr_cmd('vr mipbias -100');
    end

    imgui.Spacing();
    imgui.Separator();
    imgui.Spacing();
    imgui.Text('Draw Distance');

    local dw = { (st.draw_world or 100) * 0.01 };
    if imgui.SliderFloat('World Draw Distance', dw, 0.50, 4.00, '%.2fx') then
        vr_cmd(string.format('vr draw_world %d', math.floor(dw[1] * 100.0 + 0.5)));
    end
    local de = { (st.draw_entities or 100) * 0.01 };
    if imgui.SliderFloat('Entity Draw Distance', de, 0.50, 3.00, '%.2fx') then
        vr_cmd(string.format('vr draw_entities %d', math.floor(de[1] * 100.0 + 0.5)));
    end
    if imgui.Button('Reset Draw Distance (1.0x)') then
        vr_cmd('vr draw_world 100');
        vr_cmd('vr draw_entities 100');
    end

    imgui.Spacing();
    imgui.Separator();
    imgui.Spacing();
    if st.has_vrs then
        imgui.Text('Foveated Rendering & Visibility Mask (HW ready)');
    else
        imgui.TextDisabled('Foveated Rendering & Visibility Mask (unsupported)');
    end

    local fov_mode = st.vr_foveation or 2;
    if imgui.RadioButton('Off##vrs', fov_mode == 0) then
        vr_cmd('vr foveation 0');
    end
    imgui.SameLine();
    if imgui.RadioButton('Low##vrs', fov_mode == 1) then
        vr_cmd('vr foveation 1');
    end
    imgui.SameLine();
    if imgui.RadioButton('Medium##vrs', fov_mode == 2) then
        vr_cmd('vr foveation 2');
    end
    imgui.SameLine();
    if imgui.RadioButton('High##vrs', fov_mode == 3) then
        vr_cmd('vr foveation 3');
    end
    imgui.SameLine();
    if imgui.RadioButton('Auto##vrs', fov_mode == 4) then
        vr_cmd('vr foveation 4');
    end
    if fov_mode == 4 then
        local eff_names = { [0] = 'Off', [1] = 'Low', [2] = 'Medium', [3] = 'High' };
        local eff = st.vr_foveation_eff or 2;
        imgui.SameLine();
        imgui.TextDisabled(string.format('(%s)', eff_names[eff] or 'Medium'));
    end

    local et_label = st.gaze_valid and 'Eye-Tracked Foveation [Gaze active]' or
        (st.has_eye_gaze and 'Eye-Tracked Foveation [Fixed center]' or 'Eye-Tracked Foveation [No gaze]')
    local et = { (st.vr_eye_track or 1) ~= 0 };
    if imgui.Checkbox(et_label, et) then
        vr_cmd(string.format('vr eyetrack %d', et[1] and 1 or 0));
    end

    local vm_label = st.has_vis_mask and 'Visibility Mask (Hidden-Area Early-Z) [Active]' or
        'Visibility Mask (Hidden-Area Early-Z) [Unavailable]'
    local vm = { (st.vr_vismask or 1) ~= 0 };
    if imgui.Checkbox(vm_label, vm) then
        vr_cmd(string.format('vr vismask %d', vm[1] and 1 or 0));
    end

    local ftaa = { (st.vr_foveated_taa or 1) ~= 0 };
    if imgui.Checkbox('Foveated TAA (VRS on TAA pass)', ftaa) then
        vr_cmd(string.format('vr foveated_taa %d', ftaa[1] and 1 or 0));
    end

    local fcull = { (st.vr_frustum_cull or 1) ~= 0 };
    if imgui.Checkbox('Per-Eye Frustum Cull', fcull) then
        vr_cmd(string.format('vr frustum_cull %d', fcull[1] and 1 or 0));
    end
    if imgui.IsItemHovered() then
        imgui.SetTooltip('Culls behind-camera zone submeshes per eye before rendering.');
    end

    local dsub_label = st.has_depth_submit and
        'Submit Depth Layer (6-DOF Reprojection) [Active]' or
        'Submit Depth Layer (6-DOF Reprojection) [Unavailable]'
    local dsub = { (st.vr_depth_submit or 1) ~= 0 };
    if imgui.Checkbox(dsub_label, dsub) then
        vr_cmd(string.format('vr depth_submit %d', dsub[1] and 1 or 0));
    end
    if imgui.IsItemHovered() then
        imgui.SetTooltip('Sends per-eye depth directly to SteamVR for positional timewarp.');
    end

    if st.has_refresh_rate and st.refresh_rates and #st.refresh_rates > 0 then
        imgui.Spacing();
        imgui.Text(string.format('Display Refresh Rate (current %.0f Hz):', st.cur_refresh_hz or 0));
        local cur_hz = st.cur_refresh_hz or 0;
        for i, rhz in ipairs(st.refresh_rates) do
            if i > 1 then imgui.SameLine(); end
            local sel = (math.abs(cur_hz - rhz) < 0.5);
            if sel then imgui.PushStyleColor(ImGuiCol_Button, { 0.72, 0.54, 0.20, 0.90 }); end
            if imgui.Button(string.format('%.0f Hz##rr', rhz)) then
                vr_cmd(string.format('vr refresh %.0f', rhz));
            end
            if sel then imgui.PopStyleColor(); end
        end
    end
end

local function draw_shadows_fog_tab(st)
    imgui.Spacing();
    imgui.Text('Shadow Maps');

    local sm = st.shadow_mode or 3;
    if imgui.RadioButton('Off##shd', sm == 0) then
        vr_cmd('vr shadowmode 0');
    end
    imgui.SameLine();
    if imgui.RadioButton('Contact Ovals', sm == 1) then
        vr_cmd('vr shadowmode 1');
    end
    imgui.SameLine();
    if imgui.RadioButton('Actor SM', sm == 2) then
        vr_cmd('vr shadowmode 2');
    end
    imgui.SameLine();
    if imgui.RadioButton('Actor + Static SM', sm == 3) then
        vr_cmd('vr shadowmode 3');
    end

    imgui.Spacing();
    imgui.Text('Shadow Filter:');
    local ssoft = st.shadow_soft or 0;
    imgui.SameLine();
    if imgui.RadioButton('Sharp (2x2)', ssoft == 0) then
        vr_cmd('vr shadowsoft 0');
    end
    imgui.SameLine();
    if imgui.RadioButton('Soft (4-tap)', ssoft == 1) then
        vr_cmd('vr shadowsoft 1');
    end

    local alpha = { st.shadow_alpha or 55 };
    if imgui.SliderInt('Shadow Strength (%)', alpha, 0, 100) then
        vr_cmd(string.format('vr shadowalpha %d', alpha[1]));
    end

    local sdist = { st.shadow_dist or 54 };
    if imgui.SliderInt('Shadow Distance (m)', sdist, 20, 120) then
        vr_cmd(string.format('vr shadowdist %d', sdist[1]));
    end

    imgui.Text('Actor Shadow Map:');
    for _, sz in ipairs({ 256, 512, 1024 }) do
        imgui.SameLine();
        local sel = (st.actor_shadow_size == sz);
        if sel then imgui.PushStyleColor(ImGuiCol_Button, { 0.72, 0.54, 0.20, 0.90 }); end
        if imgui.Button(string.format('%d##act', sz)) then
            vr_cmd(string.format('vr actorshadow %d', sz));
        end
        if sel then imgui.PopStyleColor(); end
    end

    imgui.Text('Static Shadow Map:');
    for _, sz in ipairs({ 512, 1024, 2048 }) do
        imgui.SameLine();
        local sel = (st.static_shadow_size == sz);
        if sel then imgui.PushStyleColor(ImGuiCol_Button, { 0.72, 0.54, 0.20, 0.90 }); end
        if imgui.Button(string.format('%d##sta', sz)) then
            vr_cmd(string.format('vr staticshadow %d', sz));
        end
        if sel then imgui.PopStyleColor(); end
    end

    imgui.Spacing();
    imgui.Separator();
    imgui.Spacing();
    imgui.Text('Fog & Atmosphere');

    local fog_on = { st.fog_enabled ~= false };
    if imgui.Checkbox('Enable Fog', fog_on) then
        vr_cmd(string.format('vr fog %d', fog_on[1] and 1 or 0));
    end

    local fscale = { (st.fog_scale or 100) * 0.01 };
    if imgui.SliderFloat('Fog Distance', fscale, 0.25, 3.00, '%.2fx') then
        vr_cmd(string.format('vr fog_scale %d', math.floor(fscale[1] * 100.0 + 0.5)));
    end
    imgui.SameLine();
    if imgui.Button('Reset##fog') then
        vr_cmd('vr fog_scale 100');
    end

    local nb = { st.night_bright or 100 };
    if imgui.SliderInt('Night Brightness (%)', nb, 40, 150) then
        vr_cmd(string.format('vr night_bright %d', nb[1]));
    end
    imgui.SameLine();
    if imgui.Button('Reset##night') then
        vr_cmd('vr night_bright 100');
    end
end

local function draw_res_labels_tab(st)
    imgui.Spacing();
    local active_ew = st.eye_w or 2176;
    local active_eh = st.eye_h or 2176;
    local saved_scale = st.scale or 1.25;
    local next_ew = round_eye_dim(1728, saved_scale);
    local next_eh = round_eye_dim(1728, saved_scale);

    imgui.Text('3D VR Eye Resolution (per eye)');
    imgui.TextDisabled(string.format('Active: %dx%d   |   Saved: %dx%d (%.2fx)',
        active_ew, active_eh, next_ew, next_eh, saved_scale));
    if next_ew ~= active_ew or next_eh ~= active_eh then
        imgui.TextColored({ 1.0, 0.75, 0.25, 1.0 }, 'Restart required to apply new eye resolution.');
    end

    local sc = { saved_scale };
    if imgui.SliderFloat('Eye Scale', sc, 0.50, 2.00, '%.2f') then
        vr_cmd(string.format('vr scale %.3f', sc[1]));
    end
    for i, pr in ipairs(EYE_PRESETS) do
        if i > 1 then imgui.SameLine(); end
        if imgui.Button(pr.label) then
            vr_cmd(string.format('vr scale %.3f', pr.scale));
        end
    end

    imgui.Spacing();
    imgui.Separator();
    imgui.Spacing();

    local active_uw = st.ui_w or 2560;
    local active_uh = st.ui_h or 1080;
    local saved_uw = st.menu_width or 2560;
    local saved_uh = st.menu_height or 1080;

    imgui.Text('2D Overlay Window Resolution');
    imgui.TextDisabled(string.format('Active: %dx%d   |   Saved: %dx%d',
        active_uw, active_uh, saved_uw, saved_uh));
    if saved_uw ~= active_uw or saved_uh ~= active_uh then
        imgui.TextColored({ 1.0, 0.75, 0.25, 1.0 }, 'Restart required to apply new 2D resolution.');
    end

    local uw = { saved_uw };
    if imgui.SliderInt('2D Width', uw, 640, 4096) then
        vr_cmd(string.format('vr menu_width %d', uw[1]));
    end
    local uh = { saved_uh };
    if imgui.SliderInt('2D Height', uh, 480, 2160) then
        vr_cmd(string.format('vr menu_height %d', uh[1]));
    end
    for i, pr in ipairs(UI_PRESETS) do
        if i > 1 then imgui.SameLine(); end
        if imgui.Button(pr.label) then
            vr_cmd(string.format('vr menu_res %d %d', pr.w, pr.h));
        end
    end

    imgui.Spacing();
    imgui.Separator();
    imgui.Spacing();

    imgui.Text('Nameplates & Target Cursor (live)');
    local ls = { st.labelscale or 0.70 };
    if imgui.SliderFloat('Nameplate Scale', ls, 0.20, 2.50, '%.2f') then
        vr_cmd(string.format('vr labelscale %.3f', ls[1]));
    end
    local cs = { st.cursorscale or 1.00 };
    if imgui.SliderFloat('Target Cursor Scale', cs, 0.20, 2.50, '%.2f') then
        vr_cmd(string.format('vr cursorscale %.3f', cs[1]));
    end
    if imgui.Button('Reset Label Sizes') then
        vr_cmd('vr labelscale 0.70');
        vr_cmd('vr cursorscale 1.00');
    end
end

local function draw_settings_window(st)
    if not open[1] then return; end

    imgui.SetNextWindowSizeConstraints({ 580, 580 }, { 960, 920 });
    imgui.SetNextWindowSize({ 600, 620 }, ImGuiCond_FirstUseEver);
    imgui.PushStyleVar(ImGuiStyleVar_WindowPadding, { 16, 14 });
    imgui.PushStyleVar(ImGuiStyleVar_ItemSpacing, { 10, 8 });
    imgui.PushStyleVar(ImGuiStyleVar_FrameRounding, 5.0);
    imgui.PushStyleVar(ImGuiStyleVar_WindowRounding, 8.0);
    imgui.PushStyleColor(ImGuiCol_WindowBg, { 0.08, 0.08, 0.10, 0.94 });

    if imgui.Begin('VR Settings (/vr)', open) then
        local hz = (st.xr_period_ms and st.xr_period_ms > 1.0) and (1000.0 / st.xr_period_ms) or 0;
        imgui.TextDisabled(string.format('%.1f FPS | GPU %.1fms (sc %.1f + ta %.1f + rc %.1f) | %d passes | XR %.0f Hz',
            st.vr_fps or 0, st.vr_gpu_ms or 0, st.vr_gpu_scene_ms or 0,
            st.vr_gpu_taa_ms or 0, st.vr_gpu_rcas_ms or 0, st.vr_passes or 0, hz));
        imgui.Separator();
        if imgui.BeginChild('vr_tab_body', { 0, -68 }, false) then
            if imgui.BeginTabBar('vr_settings_tabs') then
                if imgui.BeginTabItem('Panel & Comfort') then
                    draw_panel_tab(st);
                    imgui.EndTabItem();
                end
                if imgui.BeginTabItem('AA & Rendering') then
                    draw_graphics_tab(st);
                    imgui.EndTabItem();
                end
                if imgui.BeginTabItem('Shadows & Fog') then
                    draw_shadows_fog_tab(st);
                    imgui.EndTabItem();
                end
                if imgui.BeginTabItem('Resolution & Labels') then
                    draw_res_labels_tab(st);
                    imgui.EndTabItem();
                end
                imgui.EndTabBar();
            end
        end
        imgui.EndChild();

        imgui.Spacing();
        imgui.Separator();
        local aa_name = AA_LABELS[st.aa_mode or 1] or '?';
        local shd_name = SHADOW_LABELS[st.shadow_mode or 3] or '?';
        imgui.TextDisabled(string.format('Eye %dx%d | 2D %dx%d | AA: %s | Shd: %s | Draw %.1fx/%.1fx',
            st.eye_w or 0, st.eye_h or 0, st.ui_w or 0, st.ui_h or 0, aa_name, shd_name,
            (st.draw_world or 100) * 0.01, (st.draw_entities or 100) * 0.01));
        if imgui.Button('Save Settings', { 140, 0 }) then
            vr_cmd('vr save');
        end
        imgui.SameLine();
        if imgui.Button('Close', { 100, 0 }) then
            open[1] = false;
        end
    end
    imgui.End();
    imgui.PopStyleColor();
    imgui.PopStyleVar(4);
end

ashita.events.register('d3d_present', 'vrmenu_present', function()
    if not xi or not xi.vr or not xi.vr.get then return; end
    local st = xi.vr.get();
    if not st or not st.enabled then return; end

    local seq = st.menu_toggle_seq or 0;
    if last_toggle_seq == nil then
        last_toggle_seq = seq;
    elseif seq ~= last_toggle_seq then
        last_toggle_seq = seq;
        open[1] = not open[1];
    end

    poll_pointer_and_dock(st);
    draw_settings_window(st);
end);

ashita.events.register('command', 'vrmenu_command', function(e)
    local args = e.command:args();
    if #args == 0 or args[1]:lower() ~= '/vr' then return; end
    if #args == 1 or args[2]:lower() == 'menu' or args[2]:lower() == 'ui' or args[2]:lower() == 'toggle' then
        e.blocked = true;
        open[1] = not open[1];
    end
end);

ashita.events.register('unload', 'vrmenu_unload', function()
    if prev_pointer_active and xi and xi.vr and xi.vr.mouse then
        xi.vr.mouse(false, 0, 0, false, false, 0);
        prev_pointer_active = false;
    end
end);
