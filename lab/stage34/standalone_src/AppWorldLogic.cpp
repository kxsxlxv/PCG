#include "AppWorldLogic.h"

#include <UnigineMesh.h>
#include <UnigineObjects.h>
#include <UnigineMaterials.h>
#include <UniginePlayers.h>
#include <UnigineGame.h>
#include <UnigineConsole.h>
#include <UnigineWindowManager.h>
#include <UnigineStreams.h>
#include <UnigineFileSystem.h>
#include <UnigineWorld.h>
#include <UnigineMathLib.h>
#include <UnigineEngine.h>

#include <cstdio>
#include <cstdlib>
#include <ctime>
#include <vector>

using namespace Unigine;
using namespace Unigine::Math;

// Stage34 standalone lab: file-driven mesh update + native screenshot.
// Camera aiming/framing uses native SDK methods (setWorldDirection + bound
// sphere); no hand-rolled quaternion. Controlled by data/stage34/sl_cmd.txt
// + sl_mesh.bin written by the Python driver from the Blender cook.

namespace {
	int g_last_rev = -1;
	int g_last_preset = -1;
	int g_settle = 0;
	int g_frame = 0;
	int g_triangles = 0;
	bool g_pending = false;
	bool g_wait_file = false;
	long long g_cap_time = 0;
	String g_capture_path;
	ObjectMeshDynamicPtr g_obj;
	PlayerSpectatorPtr g_cam;
	const float FOV = 60.0f;

	const char *CMD = "stage34/sl_cmd.txt";
	const char *MESH = "stage34/sl_mesh.bin";
	const char *STATUS = "stage34/sl_status.txt";

	void applyRenderSettings() {
		Console::run("render_camera_mode 0");
		Console::run("render_exposure 1.0");
		Console::run("render_shadows 1");
		Console::run("render_aa_preset 1");
		Console::run("render_sraa 0");
		Console::run("render_sraa_temporal 0");
		Console::run("render_camera_effects_temporal_filtering 0");
		Console::run("render_motion_blur 0");
		Console::run("render_bloom 0");
		Console::run("render_vignette_mask 0");
	}

	void hideEditorContent() {
		Vector<NodePtr> nodes;
		World::getNodes(nodes, true, true);
		for (int i = 0; i < nodes.size(); i++) {
			NodePtr node = nodes[i];
			if (!node) continue;
			if (String(node->getName()) == "ground_plane") continue;
			if (checked_ptr_cast<Object>(node)) node->setEnabled(0);
		}
	}

	void rebuildMesh() {
		FilePtr f = File::create();
		if (!f->open(MESH, "rb")) return;
		char magic[4]; f->read(magic, 4);
		if (magic[0] != 'P' || magic[1] != 'C' || magic[2] != 'G' || magic[3] != 'M') return;
		int sc = f->readInt();
		MeshPtr mesh = Mesh::create();
		Vector<String> names;
		int total_tris = 0;
		for (int s = 0; s < sc; s++) {
			int nl = f->readInt();
			char namebuf[256]; if (nl > 255) nl = 255;
			f->read(namebuf, nl); namebuf[nl] = 0;
			int vc = f->readInt();
			int ic = f->readInt();
			std::vector<float> pos(vc * 3), norm(vc * 3), uv(vc * 2);
			f->readFloatArray(pos.data(), vc * 3);
			f->readFloatArray(norm.data(), vc * 3);
			f->readFloatArray(uv.data(), vc * 2);
			std::vector<int> idx(ic);
			f->readIntArray(idx.data(), ic);
			int surf = mesh->addSurface(namebuf);
			for (int v = 0; v < vc; v++) {
				mesh->addVertex(vec3(pos[v*3], pos[v*3+1], pos[v*3+2]), surf);
				mesh->addNormal(vec3(norm[v*3], norm[v*3+1], norm[v*3+2]), surf);
				mesh->addTexCoord0(vec2(uv[v*2], uv[v*2+1]), surf);
			}
			for (int i = 0; i < ic; i++) mesh->addIndex(idx[i], surf);
			names.append(String(namebuf));
			total_tris += ic / 3;
		}
		mesh->createTangents();
		mesh->createBounds();
		ObjectMeshDynamicPtr obj = ObjectMeshDynamic::create(mesh);
		obj->setName("sl_building");
		for (int s = 0; s < names.size(); s++) {
			String path = String::format("stage34/materials/%s.mat", names[s].get());
			MaterialPtr mat = Materials::loadMaterial(path.get());
			if (!mat) mat = Materials::findManualMaterial(names[s].get());
			if (mat) obj->setMaterial(mat, s);
		}
		if (g_obj) g_obj.deleteLater();
		g_obj = obj;
		g_triangles = total_tris;
	}

	// Native auto-framing from the object's bounding sphere. preset:
	// 0 = perspective 3/4, 1 = front, 2 = side, 3 = top.
	void frameCamera(int preset, float margin) {
		if (!g_obj || !g_cam) return;
		WorldBoundSphere bs = g_obj->getWorldBoundSphere();
		vec3 center((float)bs.center.x, (float)bs.center.y, (float)bs.center.z);
		float radius = (float)bs.radius;
		if (radius < 0.001f) radius = 1.0f;
		vec3 offset;
		vec3 up(0, 0, 1);
		switch (preset) {
			case 1: offset = vec3(0, -1, 0.18f); break;          // front
			case 2: offset = vec3(-1, 0, 0.18f); break;          // side
			case 3: offset = vec3(0, 0.001f, 1); up = vec3(0, 1, 0); break; // top
			default: offset = vec3(1, -1, 0.6f); break;          // 3/4
		}
		offset.normalize();
		float aspect = 1920.0f / 1080.0f;
		float halfV = FOV * 0.5f * 0.0174532925f;
		float halfH = atanf(tanf(halfV) * aspect);
		float halfMin = (halfV < halfH) ? halfV : halfH;
		float distance = radius / sinf(halfMin) * margin;
		vec3 pos = center + offset * distance;
		g_cam->setWorldPosition(Vec3(pos.x, pos.y, pos.z));
		vec3 dir = center - pos;
		dir.normalize();
		g_cam->setWorldDirection(dir, up);
		g_cam->setFov(FOV);
	}

	void readCommand() {
		if (!FileSystem::isFileExist(CMD)) return;
		FilePtr f = File::create();
		if (!f->open(CMD, "r")) return;
		char tok[1024];
		if (f->readToken(tok, sizeof(tok)) <= 0) return;
		int rev = atoi(tok);
		if (rev <= 0 || rev == g_last_rev) return;
		if (f->readToken(tok, sizeof(tok)) <= 0) return;
		String path = tok;
		if (f->readToken(tok, sizeof(tok)) <= 0) return;
		int preset = atoi(tok);
		float margin = 1.2f;
		if (f->readToken(tok, sizeof(tok)) > 0) margin = (float)atof(tok);
		rebuildMesh();
		// Keep the camera fixed for the same preset so A/B/A share framing.
		if (preset != g_last_preset || g_last_rev < 0) {
			frameCamera(preset, margin);
			g_last_preset = preset;
		}
		g_last_rev = rev;
		g_capture_path = path;
		g_settle = 0;
		g_pending = true;
	}

	void writeStatus() {
		FilePtr f = File::create();
		if (!f->open(STATUS, "w")) return;
		String s = String::format("%d %d %d\n", g_last_rev, g_triangles, g_frame);
		f->write(s.get(), (int)s.size());
	}
}

AppWorldLogic::AppWorldLogic() {}
AppWorldLogic::~AppWorldLogic() {}

int AppWorldLogic::init() {
	// Keep rendering even when the window loses focus / is minimized.
	Engine::get()->setBackgroundUpdate(Engine::BACKGROUND_UPDATE_RENDER_ALWAYS);
	applyRenderSettings();
	hideEditorContent();
	g_cam = PlayerSpectator::create();
	g_cam->setZNear(0.1f);
	g_cam->setZFar(5000.0f);
	g_cam->setFov(FOV);
	Game::setPlayer(g_cam);
	if (EngineWindowViewportPtr win = WindowManager::getMainWindow())
		win->setSize(ivec2(1920, 1080));
	// Never show an empty scene: build the last cooked mesh if present.
	if (FileSystem::isFileExist(MESH)) {
		rebuildMesh();
		frameCamera(0, 1.2f);
		g_last_preset = 0;
	}
	return 1;
}

int AppWorldLogic::update() {
	g_frame++;
	readCommand();
	if (g_pending) {
		g_settle++;
		if (g_settle >= 90) {  // ~1.5 s: let geometry/resources become resident
			g_cap_time = (long long)time(nullptr);
			EngineWindowViewportPtr win = WindowManager::getMainWindow();
			if (win) win->screenshot(g_capture_path.get());
			g_pending = false;
			g_wait_file = true;
			g_settle = 0;
		}
	}
	if (g_wait_file) {
		g_settle++;
		bool ready = FileSystem::isFileExist(g_capture_path.get()) &&
			FileSystem::getMTime(g_capture_path.get()) >= g_cap_time;
		if (ready || g_settle > 240) {
			writeStatus();  // only after the PNG is actually saved
			g_wait_file = false;
		}
	}
	return 1;
}

int AppWorldLogic::postUpdate() { return 1; }
int AppWorldLogic::updatePhysics() { return 1; }
int AppWorldLogic::shutdown() { return 1; }
