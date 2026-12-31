"""Unit tests for the Venue-specific OpenDisplay USB stream."""
import json
import unittest
from relay import SIZE, SPS, START, Stream, metadata, packets, receiver


def packet(data):
    return bytearray(len(data).to_bytes(4,'big') + data)


def control(**fields):
    return packet(json.dumps(fields).encode())


class VenueTest(unittest.TestCase):
    def test_split_and_merged_packets(self):
        frames = [packet(b'ABC'),packet(b'12345'),packet(b'abcdefg')]
        data = b''.join(frames)
        for i in range(len(data)+1):
            buf=bytearray()
            got=list(packets(buf, data[:i], 64)) + list(packets(buf,data[i:],64))
            self.assertEqual(got,frames)
            self.assertFalse(buf)
        with self.assertRaises(ValueError):
            list(packets(bytearray(),data,2))

    def test_limit_is_device_and_orientation_specific(self):
        hello=dict(type='hello',pv=3,pixelsWide=2560,pixelsHigh=1600,
                   videoCaps=[dict(codec='h264',maxWidth=1864,maxHeight=1166),dict(codec='hevc')])
        framed=receiver(control(**hello))
        obj=metadata(framed)
        self.assertEqual(int.from_bytes(framed[:4],'big'),len(framed)-4)
        self.assertEqual((obj['maxEncodeWide'],obj['maxEncodeHigh']),SIZE)
        self.assertEqual(obj['videoCaps'][1],hello['videoCaps'][1])
        for patch in (dict(pv=4),dict(type='stats'),dict(pixelsWide=1600,pixelsHigh=2560),dict(videoCaps=[])):
            other=control(**{**hello,**patch})
            self.assertEqual(receiver(other),other)

    def test_only_constrained_high_flag_changes(self):
        stream=Stream(lambda _:None)
        header=b'{"cap":1234,"snd":1235}'+START
        frame=packet(header+SPS+START+b'\x28\x00')
        saved=frame.copy()
        stream.video(frame)
        self.assertEqual(frame,saved)
        stream.video(control(type='streamConfig',codec='h264',width=SIZE[0],height=SIZE[1]))
        stream.video(frame)
        changed=[i for i,(x,y) in enumerate(zip(saved,frame)) if x!=y]
        self.assertEqual(changed,[4+len(header)+2])
        self.assertEqual(frame[changed[0]],12)
        other=packet(header+SPS[:-1]+b'\xff'+START)
        keep=other.copy()
        stream.video(other)
        self.assertEqual(other,keep)
        stream.video(control(type='streamConfig',codec='hevc',width=SIZE[0],height=SIZE[1]))
        other=saved.copy()
        stream.video(other)
        self.assertEqual(other,saved)


if __name__=='__main__':
    unittest.main()
