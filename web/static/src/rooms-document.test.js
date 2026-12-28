// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2024 Bruno Postle <bruno@postle.net>
import { describe, it, expect } from "vitest";
import { roomsToDocument, documentToRooms } from "./rooms-document.js";
import { encodeFragment, decodeFragment } from "./fragment.js";

const ROOM = {
    vertices: [[0, 0], [4, 0], [4, 3], [1, 3]],
    elevation: 0, height: 3, stylename: "default", usage: "living",
    face_styles: ["default", "default", "blank", "default", "fancy", "default"],
};

describe("roomsToDocument", () => {
    it("writes plan coordinates, north is away from the viewer", () => {
        const doc = roomsToDocument([ROOM]);
        expect(doc.format).toBe("homemaker-rooms");
        expect(doc.rooms[0].vertices).toEqual([[0, 0], [4, 0], [4, -3], [1, -3]]);
    });

    it("keeps vertex order, so face styles stay on their walls", () => {
        const [room] = roomsToDocument([ROOM]).rooms;
        expect(room.face_styles).toEqual(ROOM.face_styles);
        expect(room.vertices.map(([x]) => x)).toEqual([0, 4, 4, 1]);
    });
});

describe("documentToRooms", () => {
    it("round-trips through JSON", () => {
        const doc = JSON.parse(JSON.stringify(roomsToDocument([ROOM])));
        expect(documentToRooms(doc)).toEqual([ROOM]);
    });

    it("loads documents without a format as they were drawn", () => {
        expect(documentToRooms({ name: "old", rooms: [ROOM] })).toEqual([ROOM]);
    });

    it("doesn't share vertices with the document", () => {
        const [room] = documentToRooms({ rooms: [ROOM] });
        room.vertices[0][0] = 99;
        expect(ROOM.vertices[0][0]).toBe(0);
    });

    it("skips rooms that aren't polygons", () => {
        const doc = { rooms: [ROOM, {}, { vertices: [[0, 0], [1, 1]] }] };
        expect(documentToRooms(doc)).toHaveLength(1);
    });

    it("returns null when there are no rooms", () => {
        expect(documentToRooms(null)).toBeNull();
        expect(documentToRooms({})).toBeNull();
    });

    it("share links have editor coordinates, as they always had", async () => {
        const doc = roomsToDocument([ROOM]);
        const rooms = await decodeFragment(await encodeFragment(documentToRooms(doc)));
        expect(documentToRooms({ rooms })[0].vertices).toEqual(ROOM.vertices);
    });
});
