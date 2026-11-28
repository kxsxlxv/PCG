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
#include <vector>

using namespace Unigine;
using namespace Unigine::Math;

// Stage34 standalone lab: file-driven mesh update + native screenshot.
// Controlled by data/stage34/sl_cmd.txt + sl_mesh.bin (written by the Python
// driver from the Blender cook). No editor / MCPBridge involved.

namespace {
	int g_last_rev = -1;
	int g_settle = 0;
	int g_frame = 0;
	int g_triangles = 0;
	bool g_pending = false;
	String g_capture_path;
	ObjectMeshDynamicPtr g_obj;
	PlayerSpectatorPtr g_cam;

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

	// Build an ObjectMeshDynamic from the flat binary exported by the driver.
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
		FilePtr dbg = File::create();
		dbg->open("stage34/sl_debug.txt", "w");
		for (int s = 0; s < names.size(); s++) {
			String path = String::format("stage34/materials/%s.mat", names[s].get());
			MaterialPtr mat = Materials::loadMaterial(path.get());
			if (!mat) mat = Materials::findManualMaterial(names[s].get());
			if (mat) obj->setMaterial(mat, s);
			if (dbg->isOpened()) {
				String line = String::format("%s -> %s\n", names[s].get(), mat ? "OK" : "NULL");
				dbg->write(line.get(), (int)line.size());
			}
		}
		if (g_obj) g_obj.deleteLater();
		g_obj = obj;
		g_triangles = total_tris;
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
		float v[8];
		for (int i = 0; i < 8; i++) {
			if (f->readToken(tok, sizeof(tok)) <= 0) return;
			v[i] = (float)atof(tok);
		}
		rebuildMesh();
		if (g_cam) {
			g_cam->setWorldPosition(Vec3(v[0], v[1], v[2]));
			g_cam->setRotation(quat(v[3], v[4], v[5], v[6]));
			g_cam->setFov(v[7]);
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
	applyRenderSettings();
	hideEditorContent();
	g_cam = PlayerSpectator::create();
	g_cam->setZNear(0.1f);
	g_cam->setZFar(2000.0f);
	g_cam->setFov(60.0f);
	Game::setPlayer(g_cam);
	return 1;
}

int AppWorldLogic::update() {
	g_frame++;
	readCommand();
	if (g_pending) {
		g_settle++;
		if (g_settle >= 30) {
			EngineWindowViewportPtr win = WindowManager::getMainWindow();
			if (win) win->screenshot(g_capture_path.get());
			writeStatus();
			g_pending = false;
		}
	}
	return 1;
}

int AppWorldLogic::postUpdate() { return 1; }
int AppWorldLogic::updatePhysics() { return 1; }
int AppWorldLogic::shutdown() { return 1; }
