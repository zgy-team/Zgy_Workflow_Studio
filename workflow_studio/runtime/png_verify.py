"""Strict bounded PNG pixel validation for camera preview artifacts."""
import hashlib
import struct
import zlib

SIGNATURE=b"\x89PNG\r\n\x1a\n"

def decode_png(path,width,height):
    # Rendered files are bounded independently of the user-controlled PNG header.
    cap=width*height*4+height+1024*1024
    with open(path,"rb") as f:data=f.read(cap+1)
    if len(data)>cap or data[:8]!=SIGNATURE:raise ValueError("Invalid or oversized preview PNG")
    pos=8;compressed=[];header=None;ended=False;idat=False
    channels=None
    while pos<len(data):
        if pos+12>len(data):raise ValueError("Truncated PNG chunk")
        length=struct.unpack_from(">I",data,pos)[0];tag=data[pos+4:pos+8]
        end=pos+12+length
        if end>len(data):raise ValueError("Truncated PNG chunk data")
        payload=data[pos+8:pos+8+length]
        if zlib.crc32(tag+payload)&0xffffffff!=struct.unpack_from(">I",data,pos+8+length)[0]:raise ValueError("PNG CRC mismatch")
        if header is None and tag!=b"IHDR":raise ValueError("Missing initial PNG header")
        if tag==b"IHDR":
            if header is not None or length!=13:raise ValueError("Invalid PNG header")
            w,h,depth,kind,compression,filter_type,interlace=struct.unpack(">IIBBBBB",payload)
            channels={0:1,2:3,4:2,6:4}.get(kind)
            if (w,h)!=(width,height) or depth!=8 or not channels or compression or filter_type or interlace:raise ValueError("Unsupported preview PNG dimensions/pixels")
            header=True
        elif tag==b"IDAT":
            if idat=="closed":raise ValueError("Noncontiguous PNG image chunks")
            compressed.append(payload);idat=True
        elif tag==b"IEND":
            if length or not idat or end!=len(data):raise ValueError("Invalid PNG end")
            ended=True;break
        elif tag[0]&32==0 and tag!=b"PLTE":
            raise ValueError("Unsupported critical PNG chunk")
        elif idat:idat="closed"
        pos=end
    if not ended:raise ValueError("PNG missing image/end")
    stride=width*channels;size=(stride+1)*height
    decoder=zlib.decompressobj()
    raw=decoder.decompress(b"".join(compressed),size+1)
    if len(raw)!=size or not decoder.eof or decoder.unconsumed_tail or decoder.unused_data:raise ValueError("PNG decoded data size mismatch")
    pixels=hashlib.sha256();prior=bytearray(stride)
    def paeth(a,b,c):
        p=a+b-c;pa=abs(p-a);pb=abs(p-b);pc=abs(p-c)
        return a if pa<=pb and pa<=pc else b if pb<=pc else c
    for row in range(height):
        offset=row*(stride+1);kind=raw[offset];line=bytearray(raw[offset+1:offset+1+stride])
        if kind==1:
            for i in range(channels,stride):line[i]=(line[i]+line[i-channels])&255
        elif kind==2:
            line=bytearray((a+b)&255 for a,b in zip(line,prior))
        elif kind==3:
            for i in range(stride):line[i]=(line[i]+((line[i-channels] if i>=channels else 0)+prior[i])//2)&255
        elif kind==4:
            for i in range(stride):line[i]=(line[i]+paeth(line[i-channels] if i>=channels else 0,prior[i],prior[i-channels] if i>=channels else 0))&255
        elif kind!=0:raise ValueError("Invalid PNG filter")
        pixels.update(line);prior=line
    return pixels.hexdigest(),hashlib.sha256(data).hexdigest()
