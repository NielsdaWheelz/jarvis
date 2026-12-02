package dev.niels.jarvis.cutover;

import android.app.Activity;
import android.app.Instrumentation;
import android.content.Context;
import android.os.Bundle;
import android.util.AtomicFile;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileNotFoundException;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.StandardCopyOption;
import java.security.MessageDigest;
import java.time.LocalDate;
import java.util.Map;
import java.util.Set;
import java.util.UUID;
import org.json.JSONArray;
import org.json.JSONObject;

public final class Cutover extends Instrumentation {
    private Bundle arguments;

    @Override public void onCreate(Bundle args) {
        arguments = args;
        start();
    }

    @Override public void onStart() {
        Bundle result = new Bundle();
        try {
            result.putString("cutover", run().toString());
            finish(Activity.RESULT_OK, result);
        } catch (Exception error) {
            result.putString("cutover_error", error.getMessage());
            finish(Activity.RESULT_CANCELED, result);
        }
    }

    private JSONObject run() throws Exception {
        Context context = getTargetContext();
        File originals = new File(context.getNoBackupFilesDir(), "draft");
        AtomicFile oldManifest = new AtomicFile(new File(originals, "draft.json"));
        JSONObject draft;
        try {
            draft = new JSONObject(new String(oldManifest.readFully(), StandardCharsets.UTF_8));
        } catch (FileNotFoundException absent) {
            draft = null;
        }
        var old = context.getSharedPreferences("pending-work-commands", Context.MODE_PRIVATE);
        JSONObject disposition = new JSONObject(arguments.getString("receipts", "{}"));
        boolean apply = arguments.getString("stage", "false").equals("true");
        JSONObject checks = new JSONObject();
        JSONArray commands = new JSONArray();
        for (Map.Entry<String, ?> entry : old.getAll().entrySet()) {
            String item = entry.getKey();
            String wire = (String) entry.getValue();
            JSONObject command = new JSONObject(wire);
            String id = command.getString("command_id");
            String operation = command.getString("operation");
            JSONObject summary = new JSONObject().put("item", item).put("id", id)
                .put("operation", operation);
            commands.put(summary);
            if (operation.equals("set_check")) {
                String date = command.getString("date");
                LocalDate day = LocalDate.parse(date);
                if (command.length() != 4 || !(command.get("checked") instanceof Boolean)
                    || !UUID.fromString(item).toString().equals(item)
                    || !UUID.fromString(id).toString().equals(id)
                    || day.getYear() < 1 || day.getYear() > 9999 || !day.toString().equals(date))
                    throw new IOException("invalid old habit check " + id);
                checks.put(item, wire);
                summary.put("date", date).put("checked", command.getBoolean("checked"));
            } else if (apply && !Set.of("confirmed", "refused", "not_entered")
                       .contains(disposition.optString(id))) {
                throw new IOException("unresolved work command " + id);
            }
        }
        JSONObject report = new JSONObject().put("commands", commands);
        if (draft != null) {
            String id = draft.getString("id");
            boolean held = draft.getBoolean("held");
            boolean addressed = !draft.isNull("ref");
            report.put("draft", apply
                ? new JSONObject().put("id", id).put("held", held).put("addressed", addressed)
                : draft);
            String receipt = disposition.optString(id);
            if (apply) {
                if (held && !Set.of("accepted", "not_entered").contains(receipt))
                    throw new IOException("unresolved draft " + id);
                if (!held || !receipt.equals("accepted")) {
                    if ((held || addressed) && !arguments.getString("reviewed", "").equals(id))
                        throw new IOException("review the unsent words for draft " + id);
                    stageDraft(context, originals, draft);
                }
            }
        }
        if (apply) {
            var now = context.getSharedPreferences("pending-habit-checks", Context.MODE_PRIVATE);
            var editor = now.edit();
            for (var it = checks.keys(); it.hasNext();) {
                String item = it.next();
                String wire = checks.getString(item);
                if (now.contains(item) && !wire.equals(now.getString(item, null)))
                    throw new IOException("current habit command already exists " + item);
                editor.putString(item, wire);
            }
            if (!editor.commit()) throw new IOException("could not stage habit checks");
        }
        return report.put("staged", apply);
    }

    private void stageDraft(Context context, File originals, JSONObject draft) throws Exception {
        File current = new File(context.getNoBackupFilesDir(), "plain-draft");
        draft.remove("ref");
        draft.put("held", false);
        // A non-entered held draft should never reuse the submission identity.
        draft.put("id", UUID.nameUUIDFromBytes(
            ("todo-completion:" + draft.getString("id")).getBytes(StandardCharsets.UTF_8)
        ).toString());
        byte[] manifest = draft.toString().getBytes(StandardCharsets.UTF_8);
        if (current.exists()) {
            if (!MessageDigest.isEqual(manifest, Files.readAllBytes(new File(current, "draft.json").toPath())))
                throw new IOException("current viewer draft already exists");
            verifyFiles(draft.getJSONArray("files"), current, null);
            return;
        }
        File staging = Files.createTempDirectory(
            context.getNoBackupFilesDir().toPath(), ".todo-draft-"
        ).toFile();
        try {
            verifyFiles(draft.getJSONArray("files"), originals, staging);
            Files.write(new File(staging, "draft.json").toPath(), manifest);
            Files.move(staging.toPath(), current.toPath(), StandardCopyOption.ATOMIC_MOVE);
        } finally {
            var files = staging.listFiles();
            if (files != null) for (File file : files) file.delete();
            staging.delete();
        }
    }

    private void verifyFiles(JSONArray files, File original, File staging) throws Exception {
        for (int index = 0; index < files.length(); index++) {
            JSONObject metadata = files.getJSONObject(index);
            String name = "file-" + metadata.getInt("slot");
            File source = new File(original, name);
            if (!source.exists() && !metadata.isNull("problem")) continue;
            MessageDigest hash = MessageDigest.getInstance("SHA-256");
            try (var input = new FileInputStream(source)) {
                byte[] bytes = new byte[8192];
                for (int read = input.read(bytes); read != -1; read = input.read(bytes))
                    hash.update(bytes, 0, read);
            }
            StringBuilder actual = new StringBuilder();
            for (byte value : hash.digest()) actual.append(String.format("%02x", value & 255));
            if (source.length() != metadata.getLong("size")
                || !actual.toString().equals(metadata.getString("sha256")))
                throw new IOException("draft file does not match " + name);
            if (staging != null) Files.copy(source.toPath(), new File(staging, name).toPath());
        }
    }
}
