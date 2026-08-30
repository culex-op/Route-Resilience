from __future__ import annotations


def build_attention_unet(input_shape: tuple[int, int, int] = (512, 512, 4)):
    """Build the Attention + ASPP U-Net from the notebook.

    TensorFlow is imported lazily so the production dashboard can run without GPU
    libraries. Install the training extras before calling this function.
    """

    import tensorflow as tf
    from keras.layers import (
        Activation,
        Add,
        Conv2D,
        Conv2DTranspose,
        Input,
        Lambda,
        MaxPooling2D,
        Multiply,
        concatenate,
    )

    def spatial_attention_block(input_feature):
        avg_pool = Lambda(lambda x: tf.reduce_mean(x, axis=-1, keepdims=True))(input_feature)
        max_pool = Lambda(lambda x: tf.reduce_max(x, axis=-1, keepdims=True))(input_feature)
        attention = Conv2D(1, (7, 7), padding="same", activation="sigmoid")(
            concatenate([avg_pool, max_pool])
        )
        return Multiply()([input_feature, attention])

    def aspp_block(input_feature, filters):
        c1 = Conv2D(filters, (1, 1), padding="same", activation="relu")(input_feature)
        c2 = Conv2D(filters, (3, 3), dilation_rate=6, padding="same", activation="relu")(
            input_feature
        )
        c3 = Conv2D(filters, (3, 3), dilation_rate=12, padding="same", activation="relu")(
            input_feature
        )
        c4 = Conv2D(filters, (3, 3), dilation_rate=18, padding="same", activation="relu")(
            input_feature
        )
        return Conv2D(filters, (1, 1), padding="same", activation="relu")(
            concatenate([c1, c2, c3, c4])
        )

    inputs = Input(shape=input_shape)

    c1 = Conv2D(64, (3, 3), activation="relu", padding="same")(inputs)
    c1 = Conv2D(64, (3, 3), activation="relu", padding="same")(c1)
    p1 = MaxPooling2D((2, 2))(c1)

    c2 = Conv2D(128, (3, 3), activation="relu", padding="same")(p1)
    c2 = Conv2D(128, (3, 3), activation="relu", padding="same")(c2)
    p2 = MaxPooling2D((2, 2))(c2)

    c3 = Conv2D(256, (3, 3), activation="relu", padding="same")(p2)
    c3 = Conv2D(256, (3, 3), activation="relu", padding="same")(c3)
    p3 = MaxPooling2D((2, 2))(c3)

    c4 = Conv2D(512, (3, 3), activation="relu", padding="same")(p3)
    c4 = Conv2D(512, (3, 3), activation="relu", padding="same")(c4)
    p4 = MaxPooling2D((2, 2))(c4)

    bottleneck = aspp_block(p4, filters=1024)

    u6 = Conv2DTranspose(512, (2, 2), strides=(2, 2), padding="same")(bottleneck)
    u6 = concatenate([u6, spatial_attention_block(c4)])
    c6 = Conv2D(512, (3, 3), activation="relu", padding="same")(u6)
    c6 = Conv2D(512, (3, 3), activation="relu", padding="same")(c6)

    u7 = Conv2DTranspose(256, (2, 2), strides=(2, 2), padding="same")(c6)
    u7 = concatenate([u7, spatial_attention_block(c3)])
    c7 = Conv2D(256, (3, 3), activation="relu", padding="same")(u7)
    c7 = Conv2D(256, (3, 3), activation="relu", padding="same")(c7)

    u8 = Conv2DTranspose(128, (2, 2), strides=(2, 2), padding="same")(c7)
    u8 = concatenate([u8, spatial_attention_block(c2)])
    c8 = Conv2D(128, (3, 3), activation="relu", padding="same")(u8)
    c8 = Conv2D(128, (3, 3), activation="relu", padding="same")(c8)

    u9 = Conv2DTranspose(64, (2, 2), strides=(2, 2), padding="same")(c8)
    u9 = concatenate([u9, spatial_attention_block(c1)])
    c9 = Conv2D(64, (3, 3), activation="relu", padding="same")(u9)
    c9 = Conv2D(64, (3, 3), activation="relu", padding="same")(c9)

    outputs = Conv2D(1, (1, 1), activation="sigmoid")(c9)
    return tf.keras.Model(inputs=[inputs], outputs=[outputs])


def centerline_dice_loss(y_true, y_pred):
    """Topology-oriented loss from the project notebook."""

    import tensorflow as tf

    def soft_erosion(mask):
        return -tf.nn.max_pool2d(-mask, ksize=3, strides=1, padding="SAME")

    def soft_dilation(mask):
        return tf.nn.max_pool2d(mask, ksize=3, strides=1, padding="SAME")

    def approximate_skeleton(mask):
        eroded = soft_erosion(mask)
        opened = soft_dilation(eroded)
        return tf.nn.relu(mask - opened)

    smooth = 1e-6
    intersection = tf.reduce_sum(y_true * y_pred)
    union = tf.reduce_sum(y_true) + tf.reduce_sum(y_pred)
    standard_dice = (2.0 * intersection + smooth) / (union + smooth)

    skel_true = approximate_skeleton(y_true)
    skel_pred = approximate_skeleton(y_pred)
    t_prec = tf.reduce_sum(skel_pred * y_true) / (tf.reduce_sum(skel_pred) + smooth)
    t_sens = tf.reduce_sum(skel_true * y_pred) / (tf.reduce_sum(skel_true) + smooth)
    cl_dice = (2.0 * t_prec * t_sens + smooth) / (t_prec + t_sens + smooth)

    return (1.0 - standard_dice) + (0.5 * (1.0 - cl_dice))

